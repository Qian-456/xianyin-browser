"""Shared read-only search and result checks for desktop and the isolated evaluator."""
import re

SEARCH_READY = r"""(() => {
 const matches=[...document.querySelectorAll('#b_results .b_algo h2 a,#content_left .result h3 a,#content_left .c-container h3 a,a[data-testid="result-title-a"]')];
 return matches.some(a=>a.getClientRects().length && a.innerText.trim());
})()"""

RANK_LINKS = r"""(a=>a.closest('#b_results .b_algo h2,#content_left h3,main article h2,main article h3,[role="main"] h3')?0:a.closest('nav,footer,header')?2:1)"""

def should_wait(state, found, attempt):
    return attempt < 6 and (state in ('empty','missing') or
                            (state=='loaded' and (not found or attempt==0)))

def allow_alternative(state, already_used, same_origin, is_search):
    if already_used or state not in ('challenge','denied','failed','empty','missing'):
        return False
    return same_origin or (is_search and state=='challenge')

def submission_state(before,after):
    def success(text):
        return bool(re.search(r'\b(?:submitted successfully|successfully submitted|the secret is|challenge completed successfully|success!|congratulations)\b|success!',text,re.I))
    if success(after) and not success(before):return 'verified'
    if re.search(r'submitting|processing|提交中',after,re.I):return 'pending'
    return 'unconfirmed'
