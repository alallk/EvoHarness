mod support;

#[test]
fn data_roots_are_distinct_and_cleaned_up() -> std::io::Result<()> {
    let first = support::isolated_data_root()?;
    let second = support::isolated_data_root()?;
    let first_path = first.path().to_path_buf();

    std::fs::write(first.path().join("fixture.yaml"), "schema_version: 1\n")?;
    assert!(!second.path().join("fixture.yaml").exists());

    first.close()?;
    assert!(!first_path.exists());
    Ok(())
}
