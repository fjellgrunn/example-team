use fjell_example_team::{demo, registration, run};
use serde_json::json;

#[test]
fn transfer_keeps_history() {
    let out = run(&demo()).unwrap();
    assert_eq!(out["revision"], 2);
    let codes: Vec<_> = out["results"]
        .as_array()
        .unwrap()
        .iter()
        .map(|x| x["code"].as_str().unwrap())
        .collect();
    assert_eq!(codes, ["taken", "transferred", "stale", "renumbered"]);
    assert_eq!(
        out["results"][1]["to"],
        json!(registration("summit", 4).unwrap())
    );
    let before = run(&json!({"task":"team"})).unwrap();
    assert_eq!(before["match"], out["match"]);
    assert_eq!(out["items"].as_array().unwrap().len(), 28);
    assert_ne!(
        registration("summit", 0).unwrap(),
        registration("harbor", 0).unwrap()
    );
}

#[test]
fn rejected_writes_keep_rows() {
    let before = run(&json!({"task":"team"})).unwrap();
    let out = run(&json!({"task":"team","changes":[
        {"revision":0,"player":"p7","to":"summit","shirt":7},
        {"revision":1,"player":"p7","to":"summit","shirt":12},
        {"revision":0,"player":"p7","to":"summit","shirt":true}
    ]}))
    .unwrap();
    assert_eq!(out["items"], before["items"]);
    assert_eq!(out["revision"], 0);
    assert!(run(&json!({"task":"team","changes":vec![json!(null);33]})).is_err());
}

#[test]
fn visibility_and_edit_contracts() {
    assert_eq!(
        run(&json!({"task":"ledger","owner":false})).unwrap(),
        json!(null)
    );
    let denied = run(&json!({"task":"team","directory":false})).unwrap();
    assert!(!denied["match"].to_string().contains("Solberg"));
    assert_eq!(run(&json!({"task":"edit"})).unwrap()["amountMinor"], -1250);
    let result = run(&json!({"task":"copy"})).unwrap();
    assert_eq!(result["created"], true);
    assert_eq!(result["retry"], false);
}
