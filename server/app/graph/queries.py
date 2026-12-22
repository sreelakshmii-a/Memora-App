"""Every Cypher statement in the project lives here, so user isolation can be
audited in one file. Any query touching user data must filter user_id on every
node pattern, not just the first."""

PING = "RETURN 1 AS ok"

# IF NOT EXISTS makes these safe to run repeatedly.
SCHEMA = [
    "CREATE CONSTRAINT entry_id IF NOT EXISTS "
    "FOR (e:Entry) REQUIRE e.id IS UNIQUE",
    "CREATE CONSTRAINT person_name IF NOT EXISTS "
    "FOR (p:Person) REQUIRE (p.user_id, p.canonical_name) IS UNIQUE",
    "CREATE CONSTRAINT place_name IF NOT EXISTS "
    "FOR (p:Place) REQUIRE (p.user_id, p.canonical_name) IS UNIQUE",
    "CREATE CONSTRAINT topic_name IF NOT EXISTS "
    "FOR (t:Topic) REQUIRE (t.user_id, t.canonical_name) IS UNIQUE",
    "CREATE CONSTRAINT heartbeat_id IF NOT EXISTS "
    "FOR (h:Heartbeat) REQUIRE h.id IS UNIQUE",
    "CREATE INDEX entry_user_date IF NOT EXISTS "
    "FOR (e:Entry) ON (e.user_id, e.entry_date)",
]
