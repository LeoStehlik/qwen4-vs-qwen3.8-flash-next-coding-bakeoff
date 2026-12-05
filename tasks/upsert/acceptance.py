import pytest
from sqlite_utils import Database

@pytest.mark.parametrize("use_old_upsert", (False, True))
def test_upsert_all_mixed_columns_leaves_omitted_columns_unchanged(use_old_upsert):
    # https://github.com/simonw/sqlite-utils/issues/873
    db = Database(memory=True, use_old_upsert=use_old_upsert)
    table = db.table("dogs")
    table.insert_all(
        [{"id": 1, "name": "Cleo", "age": 5}, {"id": 2, "name": "Nixie", "age": 6}],
        pk="id",
    )
    table.upsert_all(
        [
            {"id": 1, "age": 7},
            {"id": 2, "name": "Nixie II"},
            # A brand new row gets NULL for the columns it omits
            {"id": 3, "name": "Pancakes"},
        ],
        pk="id",
    )
    assert list(table.rows_where(order_by="id")) == [
        {"id": 1, "name": "Cleo", "age": 7},
        {"id": 2, "name": "Nixie II", "age": 6},
        {"id": 3, "name": "Pancakes", "age": None},
    ]

@pytest.mark.parametrize("use_old_upsert", (False, True))
def test_upsert_all_mixed_columns_same_pk_twice(use_old_upsert):
    # Records are applied in order, even when the same pk appears twice
    db = Database(memory=True, use_old_upsert=use_old_upsert)
    table = db.table("dogs")
    table.insert({"id": 1, "name": "Cleo", "age": 5}, pk="id")
    table.upsert_all(
        [
            {"id": 1, "name": "First"},
            {"id": 1, "age": 6},
            {"id": 1, "name": "Second"},
        ],
        pk="id",
    )
    assert list(table.rows) == [{"id": 1, "name": "Second", "age": 6}]

@pytest.mark.parametrize("use_old_upsert", (False, True))
def test_upsert_all_mixed_columns_across_chunks(use_old_upsert):
    # Columns seen in an earlier chunk must not be nulled out in a later one
    db = Database(memory=True, use_old_upsert=use_old_upsert)
    table = db.table("dogs")
    table.insert_all(
        [{"id": 1, "name": "Cleo", "age": 5}, {"id": 2, "name": "Nixie", "age": 6}],
        pk="id",
    )
    table.upsert_all(
        [{"id": 1, "age": 7}, {"id": 2, "name": "Nixie II"}], pk="id", batch_size=1
    )
    assert list(table.rows_where(order_by="id")) == [
        {"id": 1, "name": "Cleo", "age": 7},
        {"id": 2, "name": "Nixie II", "age": 6},
    ]

@pytest.mark.parametrize("use_old_upsert", (False, True))
def test_upsert_all_mixed_columns_with_conversions(use_old_upsert):
    db = Database(memory=True, use_old_upsert=use_old_upsert)
    table = db.table("dogs")
    table.insert_all(
        [{"id": 1, "name": "Cleo", "age": 5}, {"id": 2, "name": "Nixie", "age": 6}],
        pk="id",
    )
    table.upsert_all(
        [{"id": 1, "age": 7}, {"id": 2, "name": "nixie ii"}],
        pk="id",
        conversions={"name": "upper(?)"},
    )
    assert list(table.rows_where(order_by="id")) == [
        {"id": 1, "name": "Cleo", "age": 7},
        {"id": 2, "name": "NIXIE II", "age": 6},
    ]

@pytest.mark.parametrize("use_old_upsert", (False, True))
def test_upsert_all_mixed_columns_with_hash_id(use_old_upsert):
    db = Database(memory=True, use_old_upsert=use_old_upsert)
    table = db.table("dogs")
    table.insert_all(
        [{"name": "Cleo", "age": 5}, {"name": "Nixie", "age": 6}],
        hash_id="pk",
        hash_id_columns=["name"],
    )
    table.upsert_all(
        [{"name": "Cleo", "age": 7}, {"name": "Nixie"}],
        hash_id="pk",
        hash_id_columns=["name"],
    )
    assert [(r["name"], r["age"]) for r in table.rows_where(order_by="name")] == [
        ("Cleo", 7),
        ("Nixie", 6),
    ]

@pytest.mark.parametrize("old",[False,True])
def test_generator_composite_and_explicit_null(old):
    db=Database(memory=True,use_old_upsert=old); t=db.table('scores')
    t.insert_all([dict(g='g',n=1,score=10,tag='a'),dict(g='g',n=2,score=20,tag='b')],pk=('g','n'))
    t.upsert_all((r for r in [dict(g='g',n=1,tag=None),dict(g='g',n=2,score=4),dict(g='g',n=1,score=3)]),pk=('g','n'),batch_size=2)
    assert list(t.rows_where(order_by='n'))==[dict(g='g',n=1,score=3,tag=None),dict(g='g',n=2,score=4,tag='b')]

def test_new_native_rows_get_db_default():
    db=Database(memory=True);db.execute("create table t(id int primary key, tag text default 'fresh', qty int)")
    t=db.table('t');t.upsert_all([dict(id=1,tag='v'),dict(id=2,qty=3)],pk='id')
    assert t.get(2)['tag']=='fresh'

def test_native_homogeneous_batch_stays_batched():
    db=Database(memory=True);t=db.table('t');t.insert(dict(id=0,x=1),pk='id');seen=[]
    assert db.supports_on_conflict
    db.conn.set_trace_callback(seen.append)
    t.upsert_all([dict(id=i,x=i+5) for i in range(1,9)],pk='id')
    writes=[s for s in seen if s.lstrip().upper().startswith(('INSERT ','UPDATE ','REPLACE '))]
    assert len(writes)==1 and t.count==9
