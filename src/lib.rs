//! The same stateless command handler runs in Cargo and in the browser.
#![forbid(unsafe_code)]
use fjell_core::{Reader, Store, copy_verified};
use fjell_graph_api::Graph;
use fjell_lib::MemoryStore;
use fjell_types::{Error, Id, Item, Key, Result, check, loads};
use serde_json::{Value, json};

macro_rules! fixture {
    ($name:literal) => {
        serde_json::from_str::<Value>(include_str!(concat!("../fixtures/", $name, ".json")))
            .expect("checked fixture")
    };
}

pub fn team_items() -> Result<Vec<Item>> {
    loads(include_str!("../fixtures/team-items.json"))
}

fn ledger_items() -> Result<Vec<Item>> {
    loads(include_str!("../fixtures/ledger-items.json"))
}

// [example:key]
pub fn registration(team: &str, number: i64) -> Result<Key> {
    let club = Key::new("team", team)?;
    let season = club.child("season", "2026")?;
    season.child("registration", number)
}
// [/example]

fn sign(before: &Item, target: &Key, shirt: i64, at: &str) -> Result<Item> {
    Item::new(json!({
        "key":target, "refs":before.data()["refs"], "shirt":shirt,
        "position":before.data()["position"], "start":at, "end":null,
        "events":{"created":{"at":at},"updated":{"at":at},"deleted":{"at":null}}
    }))
}

fn plan(rows: &mut Vec<Item>, change: &Value, revision: i64) -> Result<Value> {
    let (Some(player), Some(team), Some(shirt), Some(expected)) = (
        change["player"].as_str(),
        change["to"].as_str(),
        change["shirt"].as_i64(),
        change["revision"].as_i64(),
    ) else {
        return Ok(json!({"code":"invalid"}));
    };
    if !matches!(team, "harbor" | "summit")
        || !(1..=99).contains(&shirt)
        || !(0..=32).contains(&expected)
        || change.as_object().is_none_or(|o| o.len() != 4)
        || Key::new("player", player).is_err()
    {
        return Ok(json!({"code":"invalid"}));
    }
    if expected != revision {
        return Ok(json!({"code":"stale"}));
    }
    let person = Key::new("player", player)?;
    let season = registration(team, 0)?.parent();
    let mut current = Vec::new();
    let mut number = 0;
    let mut taken = false;
    for row in rows.iter().filter(|i| i.key().kt() == "registration") {
        let destination = row.key().parent() == season;
        if destination {
            let Id::Number(local) = row.key().pk() else {
                return Err(Error::Invalid("registration number"));
            };
            number = number.max(local + 1);
        }
        if row.data()["end"].is_null() {
            taken |= destination && row.data()["shirt"] == shirt;
            if row.reference("player")?.as_ref() == Some(&person) {
                current.push(row);
            }
        }
    }
    let [before] = current.as_slice() else {
        return Ok(json!({"code":"absent"}));
    };
    let same_team = before.key().parent() == season;
    if same_team && before.data()["shirt"] == shirt {
        return Ok(json!({"code":"unchanged"}));
    }
    if taken {
        return Ok(json!({"code":"taken"}));
    }
    let at = format!("2026-07-01T12:00:{revision:02}.000Z");
    let mut events = before.data()["events"].clone();
    events["updated"]["at"] = json!(at);
    let updated = before.with_field("events", events)?;
    let mut staged = MemoryStore::from_items(rows)?;
    let mut keys = rows.iter().map(|i| i.key().clone()).collect::<Vec<_>>();
    let target;
    if same_team {
        target = before.key().clone();
        staged.replace(before, &updated.with_field("shirt", json!(shirt))?)?;
    } else {
        // [example:move]
        target = registration(team, number)?;
        staged.replace(before, &updated.with_field("end", json!(at))?)?;
        staged.create(&sign(before, &target, shirt, &at)?)?;
        // [/example]
        keys.push(target.clone());
    }
    let result = json!({"code":if same_team {"renumbered"} else {"transferred"},
                        "from":before.key(),"to":target});
    *rows = keys
        .iter()
        .map(|key| staged.get(key)?.ok_or(Error::Conflict))
        .collect::<Result<Vec<_>>>()?;
    Ok(result)
}

pub fn match_view(rows: &[Item], directory: bool) -> Result<Value> {
    // [example:match]
    let graph = Graph::new(&fixture!("team-schema"), rows.iter().cloned())?;
    let query = fixture!("team-query");
    graph.query(&query, |key| directory || key.kt() != "player")
    // [/example]
}

fn flag(request: &Value, name: &str) -> Result<bool> {
    request
        .get(name)
        .map_or(Ok(true), |v| v.as_bool().ok_or(Error::Invalid("bad flag")))
}

fn team(request: &Value) -> Result<Value> {
    let mut rows = team_items()?;
    let mut results = Vec::new();
    let mut revision = 0;
    if let Some(input) = request.get("changes") {
        let changes = input.as_array().ok_or(Error::Invalid("bad changes"))?;
        check(changes.len() <= 32, "too many changes")?;
        for change in changes {
            let result = plan(&mut rows, change, revision)?;
            if matches!(result["code"].as_str(), Some("renumbered" | "transferred")) {
                revision += 1;
            }
            results.push(result);
        }
    }
    Ok(json!({"revision":revision, "results":results,
        "items":rows.iter().map(Item::data).collect::<Vec<_>>(),
        "match":match_view(&rows,flag(request,"directory")?)?}))
}

// [example:entry]
fn entry_key() -> Result<Key> {
    Key::new("account", "acct-7")?
        .child("statement", "2026-11")?
        .child("entry", 0)
}
// [/example]

fn ledger(request: &Value) -> Result<Value> {
    let account = Id::from(if flag(request, "owner")? {
        "acct-7"
    } else {
        "acct-8"
    });
    let directory = flag(request, "directory")?;
    let default_query = fixture!("ledger-query");
    let query = request.get("query").unwrap_or(&default_query);
    let rows = ledger_items()?;
    // [example:ledger]
    let graph = Graph::new(&fixture!("ledger-schema"), rows)?;
    graph.query(query, |key| {
        if key.kt() == "merchant" {
            return directory;
        }
        let root = key.loc().last().map_or(key.pk(), |part| &part.lk);
        root == &account
    })
    // [/example]
}

fn address() -> Result<Value> {
    let items = loads(include_str!("../fixtures/directory-items.json"))?;
    let mut store = MemoryStore::from_items(&items)?;
    // [example:address]
    let alex = Key::new("user", "u-42")?;
    let home = alex.child("address", "home")?;
    let team = Key::new("team", "team-9")?;
    let membership = team.child("membership", "alex-morgan")?;
    let profile = store.get(&alex)?.ok_or(Error::Conflict)?;
    let address = store.get(&home)?.ok_or(Error::Conflict)?;
    let role = store.get(&membership)?.ok_or(Error::Conflict)?;
    // [/example]
    check(
        role.reference("user")?.as_ref() == Some(profile.key()),
        "invalid membership",
    )?;
    Ok(
        json!({"user":profile.data()["name"],"home":address.data()["city"],
         "membership":membership,"role":role.data()["role"]}),
    )
}

fn edit() -> Result<Value> {
    let mut store = MemoryStore::from_items(&ledger_items()?)?;
    let key = entry_key()?;
    // [example:edit]
    let current = store.get(&key)?.ok_or(Error::Conflict)?;
    let mut events = current.data()["events"].clone();
    events["updated"]["at"] = json!("2026-11-15T09:00:00.000Z");
    let changed = current
        .with_field("events", events)?
        .with_field("category", json!("reference"))?;
    store.replace(&current, &changed)?;
    // [/example]
    Ok(store.get(&key)?.ok_or(Error::Conflict)?.data().clone())
}

fn copy_entry() -> Result<Value> {
    let mut source = MemoryStore::from_items(&ledger_items()?)?;
    let mut target = MemoryStore::default();
    let key = entry_key()?;
    // [example:copy]
    let created = copy_verified(&mut source, &mut target, &key)?;
    let retry = copy_verified(&mut source, &mut target, &key)?;
    assert_eq!(source.get(&key)?, target.get(&key)?);
    // [/example]
    Ok(json!({"created":created,"retry":retry,"key":key}))
}

pub fn demo() -> Value {
    fixture!("demo")
}

pub fn run(request: &Value) -> Result<Value> {
    match request["task"].as_str() {
        Some("team") => team(request),
        Some("key") => Ok(json!(registration("harbor", 0)?)),
        Some("entry") => Ok(json!(entry_key()?)),
        Some("ledger") => ledger(request),
        Some("address") => address(),
        Some("edit") => edit(),
        Some("copy") => copy_entry(),
        _ => Err(Error::Invalid("unknown task")),
    }
}

#[cfg(target_arch = "wasm32")]
#[wasm_bindgen::prelude::wasm_bindgen]
pub fn execute(text: &str) -> std::result::Result<String, String> {
    let request: Value = serde_json::from_str(text).map_err(|_| "Invalid JSON".to_owned())?;
    run(&request)
        .map(|out| out.to_string())
        .map_err(|e| e.to_string())
}
