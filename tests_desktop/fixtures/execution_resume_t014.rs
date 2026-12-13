mod execution_resume_t014 {
    use super::*;
    use crate::integrations::execution::running_since;

    fn interrupted() -> Scenario {
        let scenario = Scenario::start("resume");
        let path = scenario.repository.join("terminal-report.json");
        let mut report: Value = serde_json::from_slice(&fs::read(&path).unwrap()).unwrap();
        report["results"][1]["attempts"] = json!([{"attempt": 1, "phase": "agent"}]);
        fs::write(path, report.to_string()).unwrap();
        let stop = scenario.desktop.stop_execution(&scenario.project, WAIT).unwrap();
        assert!(stop.verified);
        scenario.assert_source_preserved();
        scenario
    }

    fn resumed_pid(repository: &Path) -> u32 {
        let path = repository.join("resume-pid");
        wait_for(&path);
        fs::read_to_string(path).unwrap().parse().unwrap()
    }

    fn publish_next_report(repository: &Path, previous: &Value, preserves_attempt: bool) {
        resumed_pid(repository);
        let mut report = previous.clone();
        let now = OffsetDateTime::now_utc();
        let id_format = time::format_description::parse_borrowed::<2>(
            "[year][month][day]T[hour][minute][second][subsecond digits:6]Z",
        )
        .unwrap();
        report["run_id"] = json!(format!(
            "{}-{}",
            now.format(&id_format).unwrap(),
            uuid::Uuid::new_v4().simple()
        ));
        report["timestamp_utc"] = json!(now.format(&Rfc3339).unwrap());
        report["results"][1]["status"] = json!("PASSED");
        report["summary"]["passed_tasks"] = json!(2);
        report["summary"]["interrupted_tasks"] = json!(0);
        let attempts = report["results"][1]["attempts"].as_array_mut().unwrap();
        if !preserves_attempt {
            attempts.clear();
        }
        attempts.push(json!({"attempt": 2, "phase": "agent"}));
        let temp = repository.join("continued-report.tmp");
        fs::write(&temp, report.to_string()).unwrap();
        fs::rename(temp, repository.join("continued-report.json")).unwrap();
    }

    #[test]
    fn b17_confirms_a_new_live_cli_with_preserved_attempts() {
        let scenario = interrupted();
        let previous = scenario.log();
        let repository = scenario.repository.as_path();
        let result = thread::scope(|scope| {
            scope.spawn(|| publish_next_report(repository, &previous, true));
            scenario.desktop.resume_execution(&scenario.project, WAIT)
        });

        assert!(result.unwrap().verified);
        assert!(running_since(resumed_pid(repository)).is_some());
        let report = scenario.log();
        assert_ne!(report["run_id"], previous["run_id"]);
        assert_eq!(report["results"][0], previous["results"][0]);
        assert_eq!(report["results"][1]["task_id"], "T002");
        assert_eq!(
            report["results"][1]["attempts"][0],
            previous["results"][1]["attempts"][0]
        );
        assert_eq!(report["results"][1]["attempts"][1]["attempt"], 2);
        scenario.assert_source_preserved();
    }

    #[test]
    fn b17_live_cli_with_stale_log_does_not_confirm_resume() {
        let scenario = interrupted();
        let previous = scenario.log();
        let result = scenario.desktop.resume_execution(&scenario.project, WAIT);
        resumed_pid(&scenario.repository);
        assert!(!result.is_ok_and(|resume| resume.verified));
        assert_eq!(scenario.log(), previous);
        scenario.assert_source_preserved();
    }

    #[test]
    fn b17_fresh_log_without_prior_attempt_does_not_confirm_resume() {
        let scenario = interrupted();
        let previous = scenario.log();
        let repository = scenario.repository.as_path();
        let result = thread::scope(|scope| {
            scope.spawn(|| publish_next_report(repository, &previous, false));
            scenario.desktop.resume_execution(&scenario.project, WAIT)
        });

        assert!(!result.is_ok_and(|resume| resume.verified));
        let report = scenario.log();
        assert_ne!(report["run_id"], previous["run_id"]);
        assert_eq!(
            report["results"][1]["attempts"],
            json!([{"attempt": 2, "phase": "agent"}])
        );
        scenario.assert_source_preserved();
    }
}
