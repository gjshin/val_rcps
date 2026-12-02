"""매도청구 행사기간이 평가기준일 전에 끝났는데 의무보유 기간은 남은 전환사채.

앱(엔진)은 행사할 수 있는 매도청구 노드가 없으면 매도청구권을 0 으로 두고 의무보유도 보지 않는다
(decompose 의 has_call · lock_end_step). 수식 조서도 같은 기준이어야 한다 — 전에는 매도청구 대상
물량 시트만 의무보유로 전환 시작을 늦춰 매도청구권(유무가치비교법 차액)과 전환권대가가 앱과 달랐다.
"""
import io
import os
import shutil
import zipfile
from dataclasses import asdict

import pytest

from valuation import legacy as L
from valuation.case import import_legacy
from valuation.service import calculate, export_bundle
from valuation.xlsx_validation import recalculate_and_compare

SOFFICE = os.environ.get('VALUATION_SOFFICE') or shutil.which('libreoffice') or shutil.which('soffice')


def expired_call_case(**changes):
    t = L.Terms(inst='CB', d_issue='2025-06-02', d_base='2026-06-30', d_mat='2030-06-02',
                S0=12000., K0=20000., issue_px=20000., face_total=2e9, sig=.40, par=500.,
                cpn=0., ipay=12., mat_mode=1, ytm=.06, ytm_cmp=1,
                p_mode='accrue', p_yield=.06, p_cmp=1, p_s=24., p_e=48., rfx_mode=0,
                issuer_call=2, k_w=.3, k_s=3., k_e=9., k_prem=.02, k_hold=1, k_lock=25.,
                conv_class='equity', k_method=0, view='holder', gap_m=1.,
                rf_curve=[[.25, .025], [1, .027], [5, .03]], cr_curve=[[.25, .09], [1, .10], [5, .12]])
    t.cv_s = 1.; t.cv_e = 60.
    for k, v in changes.items():
        setattr(t, k, v)
    return import_legacy(asdict(t), '행사기간 끝난 매도청구 · 의무보유 남음')


def formula_book(run):
    with zipfile.ZipFile(io.BytesIO(export_bundle(run, formula=True))) as z:
        return z.read('formula_review.xlsx')


def test_engine_has_no_call_after_window():
    run = calculate(expired_call_case())
    assert run.terms.elapsed_m > run.terms.k_e      # 기준일에 행사기간이 이미 끝났다
    assert run.terms.k_lock > run.terms.elapsed_m   # 의무보유는 아직 남았다
    assert not run.raw['full']['has_call']
    assert run.raw['ca'] == 0.0


@pytest.mark.skipif(not SOFFICE, reason='LibreOffice 없음')
def test_formula_recalculates_to_app_when_call_window_expired():
    run = calculate(expired_call_case())
    r = run.raw
    got = recalculate_and_compare(formula_book(run), expected=L.formula_key_cells(run.terms, r, None))
    rows = {x[0]: x for x in got['comparison']}
    assert rows['매도청구권 (적용값)'][3] == pytest.approx(0.0, abs=1e-9)
    assert all(x[4] == '일치' for x in got['comparison'])


@pytest.mark.skipif(not SOFFICE, reason='LibreOffice 없음')
def test_formula_still_applies_lock_while_call_window_open():
    # 기준일에 행사기간이 남아 있으면 의무보유는 그대로 걸린다 — 고친 것이 이 경우를 건드리지 않는다
    run = calculate(expired_call_case(k_s=18., k_e=36.))
    assert run.raw['full']['has_call'] and run.raw['ca'] != 0.0
    got = recalculate_and_compare(formula_book(run), expected=L.formula_key_cells(run.terms, run.raw, None))
    assert all(x[4] == '일치' for x in got['comparison'])
