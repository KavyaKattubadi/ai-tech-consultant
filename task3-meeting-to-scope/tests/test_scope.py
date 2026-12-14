from app.main import chunks, extract, estimate

def test_long_transcript_is_chunked():
    parts=chunks('a'*20000,size=9000)
    assert [len(x) for x in parts]==[9000,9000,2000]

def test_requirement_keeps_source_reference():
    reqs=extract('Client: We need member search by city and category.')
    assert reqs and 'source' in reqs[0]

def test_estimates_are_ranges():
    reqs=[{'text':'Build a custom API integration','source':{'chunk':1,'line_in_chunk':1,'character_offset':0}}]
    task=estimate(reqs)[0]
    assert task['estimate_hours']['low'] <= task['estimate_hours']['high']
