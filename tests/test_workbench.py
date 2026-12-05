from fastapi.testclient import TestClient
import backend.main as api
from backend.workflow import _goal_hints

def upload(client):
    raw=b'name,email,score\n Ada ,ADA@EXAMPLE.COM,1\nBob,bad,2\n'
    response=client.post('/api/upload',files={'file':('people.csv',raw,'text/csv')})
    assert response.status_code==200
    return response.json()['dataset_id'],raw

def test_workbench_complete_flow():
    client=TestClient(api.app)
    run,raw=upload(client)
    assert client.get('/api/datasets/'+run).status_code==200
    assert client.get('/api/datasets/'+run+'/original').content==raw
    options={'dataset_id':run,'workflow_mode':'confirmation','reviewed_columns':['name','email'],'remove_duplicates':False}
    assert client.post('/api/clean',json=options).status_code==409
    plan=client.post('/api/datasets/'+run+'/plan',json=options)
    assert plan.status_code==200,plan.text
    token=plan.json()['token']
    changed={**options,'trim_text':False,'confirmed_plan_hash':token}
    assert client.post('/api/clean',json=changed).status_code==409
    result=client.post('/api/clean',json={**options,'confirmed_plan_hash':token})
    assert result.status_code==200,result.text
    workspace=client.get('/api/workspace')
    assert workspace.status_code==200,workspace.text
    assert workspace.json()['metrics']['runs']==1
    preview=client.get('/api/datasets/'+run+'/preview?view=cleaned&limit=1')
    assert preview.status_code==200,preview.text
    assert len(preview.json()['rows'])==1
    assert preview.json()['total']==2
    search=client.get('/api/datasets/'+run+'/preview?view=cleaned&search=ada')
    assert search.json()['total']==1
    changed=client.get('/api/datasets/'+run+'/preview?view=cleaned&issue=changed')
    assert changed.status_code==200
    analysis=client.get('/api/datasets/'+run+'/analysis')
    assert analysis.status_code==200,analysis.text
    assert analysis.json()['profile']['rows']==2
    report=client.get('/api/reports/'+run+'/html')
    assert report.status_code==200,report.text
    assert 'AgentClean' in report.text
    api.DATASETS.clear()
    assert client.get('/api/datasets/'+run).json()['report']['status']=='cleaned'
    assert client.get('/api/datasets/'+run+'/original').content==raw

def test_preview_validation():
    client=TestClient(api.app)
    run,_=upload(client)
    assert client.get('/api/datasets/'+run+'/preview?view=cleaned').status_code==409
    assert client.get('/api/datasets/'+run+'/preview?limit=1000').status_code==422
    assert client.get('/api/datasets/'+run+'/preview?column=missing').status_code==400
    assert client.get('/api/datasets/'+run+'/preview?issue=changed').status_code==400
    assert client.post('/api/datasets/'+run+'/plan',json={'arbitrary':'code'}).status_code==400

def test_read_only_configuration(monkeypatch):
    monkeypatch.delenv('OPENAI_API_KEY',raising=False)
    client=TestClient(api.app)
    config=client.get('/api/benchmark/config').json()
    assert config['provider_configured'] is False
    assert 'key' not in config
    assert client.get('/api/runtime').json()['annotation_review_threshold']==0.8

def test_flagging_does_not_cap():
    assert not _goal_hints('Review outliers',{'winsorize_outliers':False})['winsorize_outliers']
    assert not _goal_hints('Flag outliers',{'winsorize_outliers':False})['winsorize_outliers']
    assert _goal_hints('Cap outliers',{'winsorize_outliers':False})['winsorize_outliers']

