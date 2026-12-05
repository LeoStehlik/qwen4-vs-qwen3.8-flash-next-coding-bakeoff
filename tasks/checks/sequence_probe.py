import sqlite3
import pytest
from sqlite_utils import Database
from sqlite_utils.db import TransformError

@pytest.fixture
def db():
    return Database(memory=True)

def test_introspection_order_names_and_grouping(db):
    db.execute("create table t(a int constraint pos check(a>0) check(a<100), b int, constraint cap check(a<=b))")
    t=db["t"]
    actual=[(c.check,c.column,c.name) for c in t.checks]
    assert actual==[("a>0","a","pos"),("a<100","a",""),("a<=b","","cap")]
    assert [c.check for c in t.column_checks["a"]]==["a>0","a<100"]
    assert list(t.column_checks)==["a"]
    assert [c.name for c in t.table_checks]==["cap"]

def test_source_offsets_and_fake_tokens(db):
    db.execute("""CREATE TABLE t(s TEXT DEFAULT 'CHECK(fake)' /* CHECK(fake) */, n INTEGER constraint ok check /* note ) */ (n >= length(')')))""")
    t=db["t"]; c,=t.checks
    assert t.schema[c.start:c.end]==c.sql and c.sql=="constraint ok check /* note ) */ (n >= length(')'))"
    assert c.check=="n >= length(')')"

@pytest.mark.parametrize("expr,expected",[
    ("s IN ('one','it''s two')",["one","it's two"]),
    ("s IN (1,2,3)",[1,2,3]),
    ("s IN ('a') AND flag=1",None),
    ("flag IN (1,2)",None),
    ("s IN (lower('A'),'b')",None),
])
def test_literal_options(db,expr,expected):
    db.execute(f"create table t(s text check({expr}),flag integer)")
    actual=db['t'].checks[0].options
    if expected is None:
        assert actual is None
    else:
        assert isinstance(actual,(list,tuple)) and list(actual)==expected

def test_missing_and_virtual(db):
    assert db['absent'].checks==[]
    db.execute("create virtual table t using fts5(body)")
    assert db['t'].checks==[] and db['t'].column_checks=={} and db['t'].table_checks==[]

def test_transform_keeps_data_and_enforces_both_checks(db):
    db.execute("create table t(id integer primary key, v int check(v>=0), maxv int, constraint lim check(v<=maxv))")
    db.execute("insert into t values(1,2,3)"); t=db['t'];t.transform(column_order=['maxv','id','v'])
    assert t.get(1)['v']==2
    for v in [-1,4]:
        with pytest.raises(sqlite3.IntegrityError): db.execute("insert into t(id,v,maxv) values(2,?,3)",[v])

def test_rename_handles_literals_functions_quoted_names(db):
    db.execute('''create table t(length TEXT,"old name" TEXT, check(length("old name")>1 AND length != 'length'))''')
    db['t'].transform(rename={'length':'tag','old name':'select'})
    db.execute('insert into t(tag,"select") values(?,?)',['ok','abc'])
    for row in [('length','abc'),('ok','x')]:
        with pytest.raises(sqlite3.IntegrityError):db.execute('insert into t(tag,"select") values(?,?)',row)

def test_rename_ignores_collation_and_cast_type(db):
    db.execute("create table t(nocase text, kind integer, other text, check(other COLLATE nocase != 'FORBIDDEN' AND cast(other AS kind) >= 0 AND nocase != '' AND kind >= 0))")
    db['t'].transform(rename={'nocase':'tag','kind':'size'})
    db.execute("insert into t values('x',1,'42')")
    for row in [('x',1,'forbidden'),('',1,'42'),('x',-1,'42')]:
        with pytest.raises(sqlite3.IntegrityError):db.execute("insert into t values(?,?,?)",row)
    assert 'as kind' in db['t'].schema.lower()

def test_line_comment_newline_and_enforcement(db):
    db.execute("create table t(v int check(v>0 -- last line\n))")
    db['t'].transform()
    with pytest.raises(sqlite3.IntegrityError): db.execute("insert into t values(-1)")

def test_drop_owning_column_preserves_unrelated_check(db):
    db.execute("create table t(id int check(id>0), unused int check(unused>0))")
    db['t'].transform(drop={'unused'})
    db.execute("insert into t values(5)")
    with pytest.raises(sqlite3.IntegrityError): db.execute("insert into t values(0)")

def test_drop_referenced_column_atomic(db):
    db.execute("create table t(a int,b int,check(a<b))")
    db.execute("insert into t values(1,2)"); t=db['t']; prev=t.schema
    with pytest.raises(TransformError):t.transform(drop={'b'})
    assert t.schema==prev and list(t.rows)==[{'a':1,'b':2}]

def test_reorder_rename_and_remove_comments(db):
    db.execute("create table t(/*before_a*/ a text /*after_a*/, /*before_b*/ b int /*after_b*/, /*before_c*/ c int /*after_c*/)")
    t=db['t'];t.transform(rename={'a':'title'},column_order=('b','a','c'),drop={'c'})
    sql=t.schema
    assert sql.index('before_b') < sql.index('after_b') < sql.index('before_a') < sql.index('title') < sql.index('after_a')
    assert all(x not in sql for x in ('before_c','after_c'))
