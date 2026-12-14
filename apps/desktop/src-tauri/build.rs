const COMMANDS: &[&str] = &[
    "prepare_execution",
    "start_execution",
    "stop_execution",
    "request_exit",
    "confirm_exit",
    "check_execution_on_reopen",
    "resume_execution",
    "get_execution_status",
    "get_active_execution",
    "list_execution_history",
    "get_app_state",
    "list_recovery_issues",
    "list_recovery_options",
    "preview_restore",
    "confirm_operation",
    "cancel_operation",
    "preview_project_removal",
    "resume_project_removal",
    "preview_profile_import",
    "preview_profile_export",
    "list_projects",
    "update_project",
    "get_profile",
    "save_profile",
    "set_profile_scope",
    "save_settings",
    "validate_project_path",
    "inspect_cli",
    "install_cli",
    "inspect_skill",
    "configure_agents",
    "register_project",
];

fn main() {
    tauri_build::try_build(
        tauri_build::Attributes::new()
            .app_manifest(tauri_build::AppManifest::new().commands(COMMANDS)),
    )
    .expect("configure Desktop command permissions");
}
