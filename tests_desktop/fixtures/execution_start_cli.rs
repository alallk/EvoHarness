use std::{
    env, fs,
    path::Path,
    thread,
    time::{Duration, Instant},
};

fn main() {
    let args: Vec<_> = env::args().skip(1).collect();
    if args == ["capabilities", "--json"] {
        println!(
            r#"{{"contract_version":1,"product":"evoharness","version":"0.5.0","capabilities":["init-repo:1"]}}"#
        );
        return;
    }
    let mut evidence = vec![std::process::id().to_string()];
    evidence.extend(args);
    fs::write("invocation.tmp", evidence.join("\n")).unwrap();
    fs::rename("invocation.tmp", "invocation.txt").unwrap();
    let deadline = Instant::now() + Duration::from_secs(30);
    while !Path::new("finish").exists() && Instant::now() < deadline {
        thread::sleep(Duration::from_millis(20));
    }
}
