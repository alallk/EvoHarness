#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

use evoharness_desktop::domain::tray;

fn main() {
    let context = tauri::generate_context!();

    #[cfg(feature = "e2e")]
    let (builder, context) = e2e_app(context);

    #[cfg(not(feature = "e2e"))]
    let builder = tauri::Builder::default()
        .manage(evoharness_desktop::domain::onboarding::Desktop::new(
            evoharness_desktop::storage::root::platform_config_directory(),
        ))
        .setup(tray::install);

    evoharness_desktop::ipc::register(builder)
        .on_window_event(tray::handle_window_event)
        .run(context)
        .expect("Falha ao abrir o EvoHarness Desktop");
}

#[cfg(feature = "e2e")]
fn e2e_app(
    mut context: tauri::Context<tauri::Wry>,
) -> (tauri::Builder<tauri::Wry>, tauri::Context<tauri::Wry>) {
    use tauri::{Manager, WebviewWindowBuilder};

    let root = std::env::var_os("EVOHARNESS_DESKTOP_E2E_ROOT")
        .map(std::path::PathBuf::from)
        .filter(|path| path.is_absolute() && path.is_dir())
        .expect("EVOHARNESS_DESKTOP_E2E_ROOT deve apontar para uma pasta de teste");
    let window = &mut context.config_mut().app.windows[0];
    window.create = false;
    let window_config = window.clone();

    let builder = tauri::Builder::default()
        .plugin(tauri_plugin_wdio_webdriver::init())
        .setup(move |app| {
            let window = WebviewWindowBuilder::from_config(app, &window_config)?;
            #[cfg(target_os = "macos")]
            let window = window.incognito(true);
            #[cfg(not(target_os = "macos"))]
            let window = window.data_directory(root.join("webview"));

            app.manage(evoharness_desktop::domain::onboarding::Desktop::new(Some(
                root.clone(),
            )));
            window.build()?;
            tray::install(app)?;
            tray::install_e2e_driver(app.handle(), &root);
            Ok(())
        });
    (builder, context)
}
