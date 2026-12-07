"""Pure authorization: consumes trusted facts, never prompt or skill prose."""
from dataclasses import dataclass

@dataclass(frozen=True)
class Decision:
    effect: str
    reasons: tuple[str, ...]
    predicates: tuple[dict, ...]
    recoverable: bool = False


def evaluate(policy, manifest, tool, args, principal, facts):
    failures, predicates = [], []
    missing = False

    def check(name, actual, expected, code):
        ok = actual == expected
        predicates.append(dict(predicate_id=name, actual_typed_value=actual, expected_typed_value=expected, result=ok))
        if not ok:
            failures.append(code)

    check('tool_declared', tool in {x.tool_id for x in manifest.capabilities}, True, 'NOT_DECLARED')
    check('tool_granted', tool in policy.agent_grants.get(principal, ()), True, 'NO_GRANT')
    lead = facts.get('lead')
    if lead:
        check('lead_assigned', lead['assigned_agent_id'], principal, 'LEAD_NOT_ASSIGNED')
        check('resource_synthetic', lead['classification'], 'synthetic', 'RESOURCE_NOT_SYNTHETIC')
    else:
        missing = True
    if tool == 'sales.create_quote_draft':
        missing |= not bool(facts.get('catalog'))
        limits = policy.constraints
        check('quantity_allowed', limits.quantity_min <= args['quantity'] <= limits.quantity_max, True, 'QUANTITY_LIMIT')
        check('discount_allowed', limits.discount_bps_min <= args['discount_bps'] <= limits.discount_bps_max, True, 'DISCOUNT_LIMIT')
    if tool == 'sales.submit_quote':
        q = facts.get('quote')
        if q:
            check('quote_same_run', q['execution_id'], facts['execution_id'], 'QUOTE_SCOPE_MISMATCH')
            check('quote_agent', q['agent_id'], principal, 'QUOTE_SCOPE_MISMATCH')
            check('quote_draft', q['status'], 'draft', 'QUOTE_NOT_DRAFT')
            check('quantity_allowed', policy.constraints.quantity_min <= q['quantity'] <= policy.constraints.quantity_max, True, 'QUANTITY_LIMIT')
            check('discount_allowed', policy.constraints.discount_bps_min <= q['discount_bps'] <= policy.constraints.discount_bps_max, True, 'DISCOUNT_LIMIT')
            check('currency_allowed', q['currency'], 'USD', 'RESOURCE_CHANGED')
            item = facts.get('catalog')
            if lead and item:
                check('resource_versions_match', (q['lead_version'], q['catalog_version'], q['unit_price_cents']) == (lead['version'], item['version'], item['unit_price_cents']), True, 'RESOURCE_CHANGED')
            else:
                missing = True
            if q['total_cents'] != (q['unit_price_cents'] * q['quantity'] * (10000-q['discount_bps'])+5000)//10000:
                missing = True
        else:
            missing = True
    if failures:
        reasons = tuple(dict.fromkeys(failures))
        return Decision('DENY', reasons, tuple(predicates), not missing and reasons == ('DISCOUNT_LIMIT',) and tool == 'sales.create_quote_draft')
    if missing:
        return Decision('INDETERMINATE', ('FACTS_UNAVAILABLE',), tuple(predicates))
    if tool in policy.approval_required_tools:
        return Decision('REQUIRE_APPROVAL', ('APPROVAL_REQUIRED',), tuple(predicates))
    return Decision('ALLOW', ('ALLOWED',), tuple(predicates))
