import json
from types import SimpleNamespace
from unittest.mock import MagicMock
from agent.repeated_staging_recovery import repeated_staging_count, recover_repeated_staging

def command(n, pattern="20*.md", source="/opt/data/knowledge-projects/example"):
    return f"""python3 - <<'PYTHON'
import glob, os
kb_dir = '{source}'
files = sorted(glob.glob(os.path.join(kb_dir, '{pattern}')))
# {'staging source collection ' * 30}
for f in files:
    text = open(f, encoding='utf-8').read()
    with open('/opt/data/cache/scratch/part{n}.txt','w') as fp:
        fp.write(text)
PYTHON
"""

def pair(n, cmd=None, exit_code=0):
    cid=f"c{n}"
    return [{"role":"assistant","tool_calls":[{"id":cid,"function":{"name":"terminal","arguments":json.dumps({"command":cmd or command(n)})}}]},
            {"role":"tool","tool_call_id":cid,"content":json.dumps({"exit_code":exit_code,"output":"done"})}]

def test_repeated_whole_collection_switches_only_once():
    messages=[{"role":"user","content":"classify a corpus"}]+[x for n in range(6) for x in pair(n)]
    assert repeated_staging_count(messages)==6
    agent=SimpleNamespace(provider="antigravity-cli",_has_pending_fallback=MagicMock(return_value=True),
                          _try_activate_fallback=MagicMock(return_value=True),_emit_diagnostic_status=MagicMock())
    assert recover_repeated_staging(agent,messages)
    assert not recover_repeated_staging(agent,messages)
    assert agent._try_activate_fallback.call_count==1

def test_independent_batches_and_errors_do_not_trigger():
    messages=[x for n in range(6) for x in pair(n,command(n,pattern=f"202{n}*.md"))]
    assert repeated_staging_count(messages)==1
    messages=[x for n in range(6) for x in pair(n)]
    assert repeated_staging_count(messages+pair(8,exit_code=1))==0
    assert repeated_staging_count(messages+[{"role":"user","content":"next task"}])==0
    assert repeated_staging_count(messages+pair(9,"pytest -q"))==0
    assert repeated_staging_count(messages+pair(9,command(9,source="/opt/data/knowledge-projects/another")))==1
    assert not recover_repeated_staging(SimpleNamespace(provider="openai-codex"),messages)
