#![forbid(unsafe_code)]
use fjell_core::{Reader, Store};
use fjell_example_team::{demo, registration, run, team_items};
use fjell_lib_fs::FileStore;
use fjell_types::{Error, Result};
use serde_json::{Value, json};
use std::io;

fn files() -> Result<Value> {
    let temp = tempfile::tempdir()?;
    let key = registration("harbor", 0)?;
    let item = team_items()?
        .into_iter()
        .find(|item| item.key() == &key)
        .ok_or(Error::Conflict)?;
    // [example:files]
    let mut store = FileStore::new(temp.path())?;
    store.create(&item)?;
    assert_eq!(store.get(&key)?.as_ref(), Some(&item));
    // [/example]
    let changed = item.with_field("shirt", json!(8))?;
    assert!(matches!(store.create(&changed), Err(Error::Duplicate)));
    assert_eq!(store.get(&key)?.as_ref(), Some(&item));
    store.replace(&item, &changed)?;
    assert_eq!(store.get(&key)?.as_ref(), Some(&changed));
    store.remove(&changed)?;
    assert!(store.get(&key)?.is_none());
    Ok(json!({"key":key,"duplicate":"rejected","shirt":8,"removed":true}))
}

fn main() -> std::result::Result<(), Box<dyn std::error::Error>> {
    let arg = std::env::args().nth(1).unwrap_or_else(|| "demo".into());
    let result = match arg.as_str() {
        "--json" => run(&serde_json::from_reader(io::stdin())?)?,
        "demo" | "team" => run(&demo())?,
        "files" => files()?,
        task => run(&json!({"task":task}))?,
    };
    println!("{}", serde_json::to_string_pretty(&result)?);
    Ok(())
}
