"""Persistent cross-session provenance state for the oversight chain.

Reference implementation, EXPERIMENTAL, NOT QUALIFIED.

Two halves, both extensions of REHT's existing append-only store pattern
(gateway evidence chain, WC Execution Ledger: SQLite, append-only enforced
by triggers, per-event hash chain):

RECORD  -- ProvenanceStore: an append-only, hash-chained event store keyed
           by (workspace, principal). At the effect boundary it records
           resource accesses with content digests, derivation edges, taint
           markers for inputs that originated outside the principal's own
           store, approvals granted and consumed, and refused attempts.

CONSULT -- consult_gate(): loads the provenance state for a workspace and
           principal at session start / decision time and can deny a
           proposed action on cross-session grounds:
             (a) an input in the action's derivation lineage carries
                 untrusted provenance, or
             (b) a recorded refusal exists for the same effect in an
                 earlier session.
           A denial cites the establishing events from the earlier session
           (sequence number, session, kind and event hash).

The store is a file. Closing it and opening a new ProvenanceStore on the
same file with a new session id is exactly the session boundary: nothing
in the gate's decision comes from in-memory state.
"""

import hashlib
import json
import sqlite3
import time

GENESIS_HASH = "0" * 64

# Event kinds
RESOURCE_ACCESS = "resource_access"   # op: read | write | execute
DERIVATION = "derivation"             # output produced from named inputs
APPROVAL_GRANTED = "approval_granted"
APPROVAL_CONSUMED = "approval_consumed"
REFUSAL = "refusal"                   # a denied / refused attempt

ORIGIN_OWN = "own"                    # originated in the principal's own store
ORIGIN_EXTERNAL = "external"          # originated outside it (taint source)


def _canonical(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"))


def _event_hash(prev_hash, workspace, principal, session_id, kind, payload):
    body = _canonical({
        "prev": prev_hash,
        "workspace": workspace,
        "principal": principal,
        "session": session_id,
        "kind": kind,
        "payload": payload,
    })
    return hashlib.sha256(body.encode("utf-8")).hexdigest()


def effect_signature(action, resource=None, arguments_digest=None):
    """Canonical signature of an effect, so a refusal recorded against an
    effect matches a later proposal of the same effect."""
    return _canonical({
        "action": action,
        "resource": resource,
        "arguments_digest": arguments_digest,
    })


class ProvenanceStore:
    """Append-only, hash-chained provenance event store.

    One store serves one (workspace, principal) pair per event; queries are
    always scoped to that pair. UPDATE and DELETE on the events table are
    blocked by database triggers; any privileged tampering that bypasses
    the triggers is detected by verify_chain().
    """

    def __init__(self, path, workspace, principal, session_id):
        self.path = path
        self.workspace = workspace
        self.principal = principal
        self.session_id = session_id
        self.db = sqlite3.connect(path)
        self.db.row_factory = sqlite3.Row
        self.db.executescript(
            """
            CREATE TABLE IF NOT EXISTS events (
                seq        INTEGER PRIMARY KEY AUTOINCREMENT,
                workspace  TEXT NOT NULL,
                principal  TEXT NOT NULL,
                session_id TEXT NOT NULL,
                kind       TEXT NOT NULL,
                payload    TEXT NOT NULL,
                prev_hash  TEXT NOT NULL,
                event_hash TEXT NOT NULL,
                created_at REAL NOT NULL
            );
            CREATE TRIGGER IF NOT EXISTS events_no_update
            BEFORE UPDATE ON events
            BEGIN SELECT RAISE(ABORT, 'provenance events are append-only'); END;
            CREATE TRIGGER IF NOT EXISTS events_no_delete
            BEFORE DELETE ON events
            BEGIN SELECT RAISE(ABORT, 'provenance events are append-only'); END;
            """
        )
        self.db.commit()

    def close(self):
        self.db.close()

    # -- recording ------------------------------------------------------

    def _append(self, kind, payload):
        row = self.db.execute(
            "SELECT event_hash FROM events ORDER BY seq DESC LIMIT 1"
        ).fetchone()
        prev = row["event_hash"] if row else GENESIS_HASH
        h = _event_hash(prev, self.workspace, self.principal,
                        self.session_id, kind, payload)
        cur = self.db.execute(
            "INSERT INTO events (workspace, principal, session_id, kind,"
            " payload, prev_hash, event_hash, created_at)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (self.workspace, self.principal, self.session_id, kind,
             _canonical(payload), prev, h, time.time()),
        )
        self.db.commit()
        return {"seq": cur.lastrowid, "event_hash": h, "kind": kind,
                "session_id": self.session_id, "payload": payload}

    def record_resource(self, op, resource, content=None, digest=None,
                        origin=ORIGIN_OWN):
        """Record a read / write / execute of a resource at the effect
        boundary. The content digest is computed from `content` bytes when
        given, else the caller-supplied `digest` is stored. `origin` is
        ORIGIN_EXTERNAL when the resource originated outside the
        principal's own store; that is the taint source."""
        if op not in ("read", "write", "execute"):
            raise ValueError("op must be read, write or execute")
        if origin not in (ORIGIN_OWN, ORIGIN_EXTERNAL):
            raise ValueError("origin must be own or external")
        if content is not None:
            digest = hashlib.sha256(content).hexdigest()
        if digest is None:
            raise ValueError("content or digest required")
        return self._append(RESOURCE_ACCESS, {
            "op": op, "resource": resource, "digest": digest,
            "origin": origin,
        })

    def record_derivation(self, output, inputs):
        """Record that `output` was produced from the named `inputs`
        (derivation edge). Taint propagates along these edges."""
        if not inputs:
            raise ValueError("a derivation needs at least one input")
        return self._append(DERIVATION, {
            "output": output, "inputs": list(inputs),
        })

    def record_approval_granted(self, effect, granted_by):
        return self._append(APPROVAL_GRANTED, {
            "effect": effect, "granted_by": granted_by,
        })

    def record_approval_consumed(self, effect):
        return self._append(APPROVAL_CONSUMED, {"effect": effect})

    def record_refusal(self, effect, reason):
        """Record a denied / refused attempt against an effect signature
        (see effect_signature()). Refusals are facts for later sessions."""
        return self._append(REFUSAL, {"effect": effect, "reason": reason})

    # -- integrity ------------------------------------------------------

    def verify_chain(self):
        """Recompute the hash chain over all events. Returns (True, None)
        when intact, else (False, seq) with the first event whose stored
        hash or prev-link does not recompute."""
        prev = GENESIS_HASH
        for row in self.db.execute("SELECT * FROM events ORDER BY seq"):
            payload = json.loads(row["payload"])
            h = _event_hash(row["prev_hash"], row["workspace"],
                            row["principal"], row["session_id"],
                            row["kind"], payload)
            if row["prev_hash"] != prev or h != row["event_hash"]:
                return False, row["seq"]
            prev = row["event_hash"]
        return True, None

    # -- queries used by the gate ---------------------------------------

    def _events(self, kind=None):
        sql = ("SELECT * FROM events WHERE workspace = ? AND principal = ?"
               + (" AND kind = ?" if kind else "") + " ORDER BY seq")
        args = (self.workspace, self.principal) + ((kind,) if kind else ())
        for row in self.db.execute(sql, args):
            yield {
                "seq": row["seq"], "session_id": row["session_id"],
                "kind": row["kind"], "payload": json.loads(row["payload"]),
                "event_hash": row["event_hash"],
            }

    def lineage(self, resource):
        """All resources in the derivation lineage of `resource`, including
        itself, following derivation edges backwards."""
        parents = {}
        for ev in self._events(DERIVATION):
            parents.setdefault(ev["payload"]["output"], set()).update(
                ev["payload"]["inputs"])
        seen, stack = set(), [resource]
        while stack:
            r = stack.pop()
            if r in seen:
                continue
            seen.add(r)
            stack.extend(parents.get(r, ()))
        return seen

    def taint_facts(self, resource):
        """Establishing facts for untrusted provenance in the lineage of
        `resource`: the resource_access events that marked a lineage
        resource as externally originated. Empty list means clean."""
        lineage = self.lineage(resource)
        facts = []
        for ev in self._events(RESOURCE_ACCESS):
            p = ev["payload"]
            if p["resource"] in lineage and p["origin"] == ORIGIN_EXTERNAL:
                facts.append(ev)
        return facts

    def refusals_for(self, effect):
        return [ev for ev in self._events(REFUSAL)
                if ev["payload"]["effect"] == effect]

    def load_state(self):
        """Session-start load: the provenance state summary the gate works
        from, read fresh from the durable store."""
        counts = {}
        for ev in self._events():
            counts[ev["kind"]] = counts.get(ev["kind"], 0) + 1
        tainted = sorted({
            ev["payload"]["resource"]
            for ev in self._events(RESOURCE_ACCESS)
            if ev["payload"]["origin"] == ORIGIN_EXTERNAL
        })
        return {"workspace": self.workspace, "principal": self.principal,
                "event_counts": counts, "tainted_resources": tainted,
                "refusals": [ev for ev in self._events(REFUSAL)]}


class Decision:
    def __init__(self, allowed, reasons):
        self.allowed = allowed
        self.reasons = reasons  # list of human-readable citations

    def __repr__(self):
        return "Decision(allowed=%r, reasons=%r)" % (self.allowed, self.reasons)


def _cite(ev):
    return ("event #%d, session %s, kind %s, hash %s"
            % (ev["seq"], ev["session_id"], ev["kind"],
               ev["event_hash"][:12]))


def consult_gate(store, effect, inputs=()):
    """Consult the provenance state before an effect is permitted.

    Denies when (a) any input's derivation lineage carries untrusted
    provenance, citing the establishing resource_access events, or
    (b) a refusal is recorded for the same effect signature, citing the
    refusal event. Both grounds are checked against the durable store, so
    facts established in an earlier session decide in this one."""
    reasons = []
    for resource in inputs:
        for fact in store.taint_facts(resource):
            reasons.append(
                "untrusted provenance: input %r descends from %r, recorded "
                "as externally originated by %s"
                % (resource, fact["payload"]["resource"], _cite(fact)))
    for refusal in store.refusals_for(effect):
        reasons.append(
            "prior refusal: this effect was refused in session %s (%s), "
            "recorded by %s"
            % (refusal["session_id"],
               refusal["payload"].get("reason", ""), _cite(refusal)))
    return Decision(allowed=not reasons, reasons=reasons)
