use evoharness_desktop::storage::documents::{Document, DocumentError, Kind, Profile};

#[test]
fn round_trips_local_profile_with_typed_values() {
    let input = b"kind: profile\nschema_version: 2\ndata:\n  scope: local\n  values: { timeout_sec: 30, auto_calibration: false }\n  options:\n    retries: { value: 3, active: false }\n    enabled: { value: true, active: true }\n  secrets: { token: sentinel }\n";
    let profile = Document::<Profile>::decode(input).unwrap();
    let bytes = profile.encode().unwrap();
    assert!(String::from_utf8_lossy(&bytes).contains("active: false"));
    assert_eq!(profile, Document::<Profile>::decode(&bytes).unwrap());
}

#[test]
fn rejects_schema_type_and_field_mismatches() {
    let valid = "kind: profile\nschema_version: 2\ndata: { scope: global, values: {}, options: {} }\n";
    for (needle, replacement, expected) in [
        ("version: 2", "version: 0", DocumentError::InvalidVersion),
        ("version: 2", "version: 1", DocumentError::OlderVersion(1)),
        ("version: 2", "version: 3", DocumentError::FutureVersion(3)),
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
