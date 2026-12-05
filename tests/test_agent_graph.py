import threading

import pandas as pd
import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from backend import main as api, workflow
from backend.agent_graph import compare_frames


def test_graph_has_separate_verifier_and_measured_timings():
    source=pd.DataFrame({'name':[' Ada ','Bob']})
    events=[]
    result=workflow.run_workflow(source,{'remove_duplicates':False},events.append)
    assert result['engine']=='langgraph'
    assert result['comparison']['changed_cells']==1
    assert source.iloc[0,0]==' Ada '
    assert 'Operation Verifier' in [e['agent'] for e in result['trace']]
    assert any(e['status']=='running' for e in events)
    assert all(t['duration_ms']>=0 for t in result['stage_timings'])


def test_source_mapping_survives_two_row_removals():
    source=pd.DataFrame({'name':[' A ','A',None,' B ']})
    result=workflow.run_workflow(source,{'missing_strategy':'drop_rows'})
    assert result['source_row_positions']==[0,3]
    assert result['comparison']['changed_cells']==2
    assert result['comparison']['rows_removed']==2


def test_retry_uses_last_verified_input(monkeypatch):
    seen=[]
    def flaky(frame,params):
        seen.append(frame.iloc[0,0])
        frame.iloc[0,0]='broken'
        if len(seen)==1:
            raise RuntimeError('failure')
        frame.iloc[0,0]='Ada'
        return frame,'Recovered'
    monkeypatch.setitem(workflow.FUNCTION_REGISTRY,'trim_text',flaky)
    result=workflow.run_workflow(pd.DataFrame({'name':[' Ada ']}),{})
    assert seen==[' Ada ',' Ada ']
    assert sum(e['status']=='retry' for e in result['trace'])==1
    assert next(o for o in result['operation_results'] if o['operation']=='trim_text')['attempts']==2


def test_row_removal_must_not_mutate_survivors(monkeypatch):
    monkeypatch.setitem(workflow.FUNCTION_REGISTRY,'remove_duplicates',
                        lambda frame,params:(pd.DataFrame({'name':['invented']}),'bad'))
    with pytest.raises(RuntimeError,match='bounded retry'):
        workflow.run_workflow(pd.DataFrame({'name':['Ada','Ada']}),{})


def test_comparison_distinguishes_blank_and_null_and_types():
    result=compare_frames(pd.DataFrame({'x':['',None],'n':['1','2']}),
                          pd.DataFrame({'x':[None,None],'n':[1,2]}),[0,1])
    assert result['changed_cells']==1
    assert result['type_changed_columns']==1


def test_preview_maps_original_values_after_restart_and_dedup():
    client=TestClient(api.app)
    upload=client.post('/api/upload',files={'file':('sample.csv',b'name\n A \nA\n B \n','text/csv')}).json()
    dataset_id=upload.get('dataset_id') or upload['id']
    response=client.post('/api/clean',json={'dataset_id':dataset_id})
    assert response.status_code==200,response.text
    assert response.json()['report']['comparison']['changed_cells']==2
    api.DATASETS.clear()
    preview=client.get(f'/api/datasets/{dataset_id}/preview?view=cleaned&issue=changed').json()
    assert preview['aligned'] is True
    assert preview['total']==2
    assert preview['rows'][1]['source_position']==2
    assert preview['rows'][1]['original']['name']==' B '


def test_same_run_cannot_execute_concurrently(monkeypatch):
    entered=threading.Event();release=threading.Event();errors=[]
    def hold(*args,**kwargs):
        entered.set();release.wait(5)
        return {}
    monkeypatch.setattr(api,'_execute_clean_locked',hold)
    options=api.CleanOptions(dataset_id='concurrent')
    def worker():
        try:api._execute_clean(options)
        except Exception as exc:errors.append(exc)
    thread=threading.Thread(target=worker)
    thread.start()
    try:
        assert entered.wait(3)
        with pytest.raises(HTTPException) as error:
            api._execute_clean(options)
        assert error.value.status_code==409
    finally:
        release.set();thread.join(5)
    assert not errors
    assert 'concurrent' not in api.ACTIVE_RUNS


def test_empty_plan_completes():
    result=workflow.run_workflow(pd.DataFrame({'name':['Ada']}),{
        name:False for name in ['normalize_missing_values','trim_text','normalize_dates',
                               'normalize_identifiers','normalize_categories','convert_numeric','remove_duplicates']})
    assert result['operation_results']==[]
    assert result['comparison']['changed_cells']==0
