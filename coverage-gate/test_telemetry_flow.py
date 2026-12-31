"""Run with python3 -m unittest -v test_telemetry_flow."""
import unittest

from telemetry_flow import (
    DataClass as D, Declaration, Flow, Observation, Purpose as P,
    Surface as S, Verdict as V, compare,
)

SCOPE = {S.OPEN_CHAT}
SIGNAL = Flow(S.OPEN_CHAT, 1, D.DEVICE_SIGNAL)
ACCOUNT = Flow(S.OPEN_CHAT, 1, D.ACCOUNT_IDENTIFIER)
TITLE = Flow(S.OPEN_CHAT, 1, D.CONVERSATION_TITLE)
HEALTH = Flow(S.OPEN_CHAT, 1, D.HEALTH_RELATED_CONTENT)
POLICY = [Declaration(SIGNAL, P.FRAUD_PREVENTION),
          Declaration(ACCOUNT, P.FRAUD_PREVENTION)]


def observed(*flows, complete=True):
    return Observation(S.OPEN_CHAT, frozenset(flows), complete)


class TelemetryFlowTests(unittest.TestCase):
    def test_declared_fraud_signals_match_only_within_scope(self):
        r = compare(SCOPE, POLICY, [observed(SIGNAL, ACCOUNT)])
        self.assertEqual(r.verdict, V.MATCH_WITHIN_SCOPE)
        self.assertFalse(r.purpose_verified)
        self.assertEqual(r.scope, SCOPE)
        self.assertEqual(r.completed, SCOPE)

    def test_undeclared_title_and_health_content_on_declared_processor(self):
        r = compare(SCOPE, POLICY, [observed(SIGNAL, ACCOUNT, TITLE, HEALTH)])
        self.assertEqual(r.verdict, V.DEVIATION)
        self.assertEqual(r.undeclared, {TITLE, HEALTH})

    def test_recipient_is_not_interchangeable(self):
        copied = Flow(S.OPEN_CHAT, 2, D.DEVICE_SIGNAL)
        r = compare(SCOPE, POLICY, [observed(SIGNAL, copied)])
        self.assertEqual(r.undeclared, {copied})

    def test_unknown_recipient_prevents_match(self):
        unknown = Flow(S.OPEN_CHAT, None, D.DEVICE_SIGNAL)
        r = compare(SCOPE, POLICY, [observed(SIGNAL, unknown)])
        self.assertEqual(r.verdict, V.INCONCLUSIVE)
        self.assertEqual(r.unresolved, {unknown})
        self.assertEqual(r.declared_not_observed, frozenset())

    def test_unknown_class_prevents_match(self):
        unknown = Flow(S.OPEN_CHAT, 1, D.UNKNOWN)
        self.assertEqual(compare(SCOPE, POLICY, [observed(unknown)]).verdict,
                         V.INCONCLUSIVE)

    def test_missing_scenario_is_not_a_pass(self):
        r = compare({S.OPEN_CHAT, S.LOGIN}, POLICY, [observed(SIGNAL, ACCOUNT)])
        self.assertEqual(r.verdict, V.INCONCLUSIVE)
        self.assertEqual(r.incomplete, {S.LOGIN})

    def test_partial_observation_is_not_a_pass(self):
        r = compare(SCOPE, POLICY, [observed(SIGNAL, complete=False)])
        self.assertEqual(r.verdict, V.INCONCLUSIVE)
        self.assertEqual(r.declared_not_observed, frozenset())

    def test_deviation_survives_partial_coverage(self):
        r = compare(SCOPE, POLICY, [observed(TITLE, complete=False)])
        self.assertEqual(r.verdict, V.DEVIATION)
        self.assertEqual(r.undeclared, {TITLE})

    def test_declared_absent_is_informational(self):
        r = compare(SCOPE, POLICY, [observed(SIGNAL)])
        self.assertEqual(r.verdict, V.MATCH_WITHIN_SCOPE)
        self.assertEqual(r.declared_not_observed, {ACCOUNT})

    def test_out_of_scope_flow_is_visible(self):
        extra = Flow(S.LOGIN, 1, D.DEVICE_SIGNAL)
        r = compare(SCOPE, POLICY, [observed(SIGNAL), Observation(S.LOGIN, {extra}, True)])
        self.assertEqual(r.verdict, V.DEVIATION)
        self.assertEqual(r.out_of_scope, {S.LOGIN})

    def test_empty_outside_scope_is_inconclusive(self):
        r = compare(SCOPE, POLICY, [observed(SIGNAL), Observation(S.LOGIN, set(), True)])
        self.assertEqual(r.verdict, V.INCONCLUSIVE)

    def test_explicit_no_telemetry_policy(self):
        self.assertEqual(compare(SCOPE, [], [observed()]).verdict, V.MATCH_WITHIN_SCOPE)
        self.assertEqual(compare(SCOPE, [], []).verdict, V.INCONCLUSIVE)
        self.assertEqual(compare(SCOPE, [], [observed(SIGNAL)]).verdict, V.DEVIATION)

    def test_duplicate_scenario_rejected(self):
        with self.assertRaises(ValueError):
            compare(SCOPE, POLICY, [observed(SIGNAL), observed(ACCOUNT)])

    def test_no_raw_payload_or_identifier_accepted(self):
        with self.assertRaises(ValueError):
            Flow(S.OPEN_CHAT, "user-id", D.DEVICE_SIGNAL)
        with self.assertRaises(ValueError):
            Flow(S.OPEN_CHAT, 1, "raw title")
        with self.assertRaises(ValueError):
            Flow(S.OPEN_CHAT, True, D.DEVICE_SIGNAL)

    def test_declared_purpose_is_not_actual_purpose(self):
        other = Declaration(SIGNAL, P.ANALYTICS)
        r = compare(SCOPE, POLICY + [other], [observed(SIGNAL, ACCOUNT)])
        self.assertIn(other, r.declarations)
        self.assertFalse(r.purpose_verified)

    def test_inputs_cannot_mutate_observation_snapshot(self):
        flows = {SIGNAL}
        o = Observation(S.OPEN_CHAT, flows, True)
        flows.add(TITLE)
        self.assertEqual(o.flows, {SIGNAL})

    def test_wrong_surface_rejected(self):
        with self.assertRaises(ValueError):
            Observation(S.LOGIN, {SIGNAL}, True)

    def test_unresolved_declaration_rejected(self):
        with self.assertRaises(ValueError):
            Declaration(Flow(S.OPEN_CHAT, None, D.DEVICE_SIGNAL), P.FRAUD_PREVENTION)

    def test_no_declared_scope_rejected(self):
        with self.assertRaises(ValueError):
            compare([], [], [])


if __name__ == "__main__":
    unittest.main()
