import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "process"))
import tempfile
from types import SimpleNamespace
from unittest.mock import patch, Mock
import tiki_control as c
import extract_data_from_id as core
import extract_split

with tempfile.TemporaryDirectory() as tmp, patch.object(c, 'ctl') as ctl, patch.object(c.discord_notify, 'post') as post, patch.object(c.discord_notify,'SECRET') as secret, patch.object(c.discord_notify,'valid',return_value=True):
    c.STATE=Path(tmp)
    c.DRIVE=Mock()
    c.DRIVE.is_mount.return_value=True
    c.tick()
    assert ctl.call_count==2
    for version in c.VERSIONS:
        a,b=core.RateLimiter(1),core.RateLimiter(2)
        a.guard=c.Guard(a,version)
        b.guard=c.Guard(b,'other')
        core.worker.client=Mock()
        core.worker.client.get.return_value=SimpleNamespace(status_code=403,content=b'',headers={})
        try:
            core.fetch(123,a,single_attempt=True)
        except core.EndpointFailure as e:
            assert e.status==403
        else:
            raise AssertionError()
        assert b.stop.wait(1) and a.stop.is_set() and not b.acquire()
        ctl.reset_mock()
        post.reset_mock()
        post.side_effect=OSError
        try:
            c.tick()
        except RuntimeError:
            pass
        post.side_effect=None
        c.tick()
        c.tick()
        assert not ctl.called and post.call_count==2
        c.main('resume')
        assert not (c.STATE/'paused').exists()
    with patch.object(extract_split,'run_split',return_value=1):
        assert c.run('v1')==0 and c.sys.argv[-1]=='1'
        ctl.reset_mock()
        c.tick()
        ctl.assert_called_once_with('--no-block','start',c.UNITS[1])
        assert c.run('v2')==0 and c.sys.argv[-1]=='2'
        ctl.reset_mock()
        c.tick()
        assert not ctl.called
    print('PASS: rates, 403 from either worker, peer stop, alert retry/dedup, pause, resume, completion')

with tempfile.TemporaryDirectory() as tmp, patch.object(c, 'ctl'), patch.object(extract_split,'run_split',return_value=0):
    c.STATE=Path(tmp)
    cfg=c.tiki_settings.defaults()
    cfg['v2'].update(rate=0.5,workers=4,limit=250)
    c.tiki_settings.write(c.STATE,'settings.json',cfg)
    c.run('v2')
    assert c.sys.argv[1:]==['--workers','4','--rate','0.5','--limit','250']
    c.main('pause')
    c.main('resume')
    assert (c.STATE/'v2.done').exists()
    c.main('pause')
    cfg['v2']['limit']=None
    c.tiki_settings.write(c.STATE,'settings.json',cfg)
    c.main('resume')
    assert not (c.STATE/'v2.done').exists()
    print('PASS: saved argv, limit completion and expansion')
