pub fn isolated_data_root() -> std::io::Result<tempfile::TempDir> {
    tempfile::Builder::new()
        .prefix("evoharness-test-")
        .tempdir()
}
