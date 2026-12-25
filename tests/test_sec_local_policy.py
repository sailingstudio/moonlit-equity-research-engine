from unittest.mock import patch
from urllib.error import HTTPError
from server import moonlit_sec_service as sec,business_model_service as business
JSON='https://data.sec.gov/api/xbrl/companyfacts/CIK0000920760.json'
HTML='https://www.sec.gov/Archives/edgar/data/920760/000092076026000001/doc.htm'


def test_sec_contact_required_and_shared_cooldown(monkeypatch):
    monkeypatch.delenv('MOONLIT_SEC_USER_AGENT',raising=False)
    with patch.object(sec,'build_opener') as opener:
        assert sec._get(JSON) is None
        assert business.primary_filing_html.__wrapped__(HTML) is None
        opener.assert_not_called()
    monkeypatch.setenv('MOONLIT_SEC_USER_AGENT','Moonlit test operator contact@example.invalid')
    monkeypatch.setattr(sec,'_blocked_until',0.0);monkeypatch.setattr(sec,'_last',0.0)
    with patch.object(sec,'build_opener') as opener,patch.object(sec.time,'sleep'):
        opener.return_value.open.side_effect=HTTPError(JSON,429,'rate',{'Retry-After':'120'},None)
        assert sec._get(JSON) is None
        assert sec._blocked_until>sec.time.monotonic()+110
        assert business.primary_filing_html.__wrapped__(HTML) is None
        assert opener.return_value.open.call_count==1
        assert sec.fetch_sec_bytes('https://untrusted.invalid',accept='application/json',max_bytes=100,timeout=1) is None
