use evoharness_desktop::storage::documents::{Document, DocumentError, Kind, Profile};

#[test]
fn round_trips_local_profile_with_typed_values() {
    let input = b"kind: profile\nschema_version: 1\ndata:\n  scope: local\n  options:\n    retries: { value: 3, active: false }\n    enabled: { value: true, active: true }\n  secrets: { token: sentinel }\n";
    let profile = Document::<Profile>::decode(input).unwrap();
    let bytes = profile.encode().unwrap();
    assert!(String::from_utf8_lossy(&bytes).contains("active: false"));
    assert_eq!(profile, Document::<Profile>::decode(&bytes).unwrap());
}

#[test]
fn rejects_schema_type_and_field_mismatches() {
    let valid = "kind: profile\nschema_version: 1\ndata: { scope: global, options: {} }\n";
    for (needle, replacement, expected) in [
        ("version: 1", "version: 0", DocumentError::InvalidVersion),
        ("version: 1", "version: 2", DocumentError::FutureVersion(2)),
        (
            "kind: profile",
            "kind: catalog",
            DocumentError::WrongKind(Kind::Profile),
        ),
        ("scope: global", "scope: project", DocumentError::Invalid),
        ("options: {}", "unknown: {}", DocumentError::Invalid),
    ] {
        assert_eq!(
            Document::<Profile>::decode(valid.replace(needle, replacement).as_bytes()),
            Err(expected)
        );
    }
}
