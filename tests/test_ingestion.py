import io
import pandas as pd
import pytest
from fastapi.testclient import TestClient
from openpyxl import Workbook
import backend.main as api
from backend.ingestion import ingest, IngestionError
from backend.workflow import annotate_columns

def test_csv_lexical_values_and_bom():
    frame, meta = ingest(b'\xef\xbb\xbfid,code,amount,blank\r\n00123,NA,12345678901234567890,\r\n', 'csv', 10, 10)
    assert frame.iloc[0].tolist() == ['00123','NA','12345678901234567890',None]
    assert meta['encoding']=='utf-8-sig'

def test_quoted_csv_multiline():
    frame,_=ingest(b'name,note\nAda,"first\nsecond, part"\n', 'csv', 10,10)
    assert frame.iloc[0]['note']=='first\nsecond, part'

@pytest.mark.parametrize('raw',[b'a,b\n1,2,3\n',b'a,b\n1\n',b'a\n"unfinished',b'\xff\xfehello'])
def test_invalid_csv_rejected(raw):
    with pytest.raises(IngestionError):
        ingest(raw,'csv',10,10)

def test_limits_and_header_only():
    with pytest.raises(IngestionError):
        ingest(b'a\n1\n2\n','csv',1,5)
    with pytest.raises(IngestionError):
        ingest(b'a,b\n1,2\n','csv',10,1)
    frame,_=ingest(b'a,b\n','csv',10,5)
    assert len(frame)==0 and len(frame.columns)==2

def test_xlsx_formulas_identifiers_and_sheets():
    book=Workbook()
    book.active.append(['id','formula','code'])
    book.active.append(['00123','=1+2','NA'])
    book.create_sheet('Other')
    stream=io.BytesIO()
    book.save(stream)
    frame,meta=ingest(stream.getvalue(),'xlsx',10,10)
    assert frame.iloc[0].tolist()==['00123','=1+2','NA']
    assert any('formula' in w for w in meta['warnings'])
    assert any('first worksheet' in w for w in meta['warnings'])

def test_source_and_profile_survive_reload():
    client=TestClient(api.app)
    raw=b'id,code,code, amount \n00123,NA,untouched, 12 \n'
    response=client.post('/api/upload',files={'file':('data.csv',raw,'text/csv')})
    assert response.status_code==200,response.text
    body=response.json()
    assert body['preview'][0]['id']=='00123'
    assert body['preview'][0]['code']=='NA'
    assert body['profile']['column_profile'][0]['leading_zero_cells']==1
    assert body['profile']['column_profile'][1]['null_marker_cells']==1
    assert list(body['preview'][0])==['id','code','code_2','amount']
    api.DATASETS.clear()
    detail=client.get('/api/datasets/'+body['dataset_id']).json()
    assert detail['original_profile']['ingestion']['column_labels'][2]['imported']=='code_2'
    preview=client.get('/api/datasets/'+body['dataset_id']+'/preview').json()
    assert preview['rows'][0]['values']['id']=='00123'
    assert client.get('/api/datasets/'+body['dataset_id']+'/original').content==raw

def test_uncertain_columns_require_explicit_review():
    client=TestClient(api.app)
    run=client.post('/api/upload',files={'file':('data.csv',b'name\n Ada \n','text/csv')}).json()['dataset_id']
    options={'dataset_id':run,'workflow_mode':'confirmation'}
    path='/api/datasets/'+run+'/plan'
    assert client.post(path,json=options).status_code==409
    assert client.post(path,json={**options,'reviewed_columns':['unknown']}).status_code==400
    reviewed={**options,'reviewed_columns':['name']}
    plan=client.post(path,json=reviewed)
    assert plan.status_code==200,plan.text
    result=client.post('/api/clean',json={**reviewed,'confirmed_plan_hash':plan.json()['token']})
    assert result.status_code==200,result.text
    assert result.json()['report']['options']['reviewed_columns']==['name']

def test_numeric_sample_cannot_hide_mixed_values():
    values=[str(n) for n in range(100)]
    values[1]='unparseable'
    annotation=annotate_columns(pd.DataFrame({'value':values}))[0]
    assert annotation['needs_review']
    assert annotation['detected_type']=='text'
    assert 'Full-column' in annotation['evidence'][-1]

