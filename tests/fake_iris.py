"""A stand-in for the `iris` module, built on sqlite, so the SQL our Layer 2 Python sends can be exercised on a
laptop. It proves our statements are well formed and our row handling is right. It does NOT prove anything about
InterSystems IRIS SQL (dialect, privileges, column names). See FIRST-RUN-UNKNOWNS.md."""
import sqlite3
import sys
import types

from core import mapping


class _Gref(dict):
    def __getitem__(self, k):
        return self.get(k)


class SQLError(Exception):
    """Stands in for the error iris.sql.exec raises."""


def install():
    con = sqlite3.connect(":memory:", check_same_thread=False)
    con.execute("ATTACH ':memory:' AS SC_Data")
    con.execute("ATTACH ':memory:' AS Rush")
    for t in mapping.TABLES:
        con.execute("CREATE TABLE SC_Data.%s (%s)" % (t.sco_table, ", ".join(t.sco_columns())))
    con.execute("CREATE TABLE SC_Data.Issue (uid, description, severity, status, triggerType, triggerObjectId, "
                "impactedObjectType, impactedObjectId, recordCreatedTime)")
    con.execute("CREATE TABLE Rush.Reading (HourUtc PRIMARY KEY, Pct, TempC, Source)")
    con.execute("CREATE TABLE Rush.Window (WKey PRIMARY KEY, StartUtc, EndUtc, PeakPct, IssueUid)")
    con.execute("CREATE TABLE Rush.ErrorEvent (EKey PRIMARY KEY, RowKind, Source, RunScope, StepName, MessageText, RecordRef, "
                "AtUtc, DetailJson)")
    store = {}

    class SQL:
        @staticmethod
        def exec(statement, *args):
            cur = con.execute(statement, args)
            # Stack run 48441689565: every first record of the error log failed on the product with an SQLError that had
            # no text. The first statement was a DELETE that matched no row, so the stand-in treats a DELETE or UPDATE
            # that touches nothing as that error. (Taken to be the cause; the code now never sends such a statement.)
            if statement.lstrip()[:6].upper() in ("DELETE", "UPDATE") and cur.rowcount == 0:
                raise SQLError("")
            return cur.fetchall()

    mod = types.ModuleType("iris")
    mod.sql = SQL()
    mod.gref = lambda name: store.setdefault(name, _Gref())
    sys.modules["iris"] = mod
    return con


def uninstall():
    sys.modules.pop("iris", None)
