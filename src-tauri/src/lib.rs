mod app;
mod auth;
mod config;
mod content;
mod install;
mod launch;
#[cfg(test)]
mod live;
mod loaders;
mod net;
mod servers;
mod skins;
mod system;
mod version;
mod worlds;

use tauri::Manager;

pub fn run() {
    tauri::Builder::default()
        .plugin(tauri_plugin_single_instance::init(|app, _, _| {
            if let Some(w) = app.get_webview_window("main") {
                let _ = w.unminimize();
                let _ = w.set_focus();
            }
        }))
        .plugin(tauri_plugin_dialog::init())
        .plugin(tauri_plugin_opener::init())
        .manage(app::App::new())
        .invoke_handler(tauri::generate_handler![
            app::bootstrap,
            app::save_settings,
            app::set_username,
            app::select_profile,
            app::create_profile,
            app::save_profile,
            app::duplicate_profile,
            app::delete_profile,
            app::export_profile,
            app::list_versions,
            app::installed_versions,
            app::delete_version,
            app::loader_versions,
            app::play,
            app::cancel,
            app::search_content,
            app::install_content,
            app::list_content,
            app::identify_content,
            app::toggle_content,
            app::remove_content,
            app::update_mods,
            app::install_modpack,
            app::list_worlds,
            app::backup_world,
            app::restore_world,
            app::delete_backup,
            app::ping_server,
            app::save_server,
            app::delete_server,
            app::ms_login,
            app::ms_logout,
            app::current_skin,
            app::skin_from_player,
            app::skin_from_file,
            app::export_skin,
            app::upload_skin,
            app::list_capes,
            app::set_cape,
            app::list_logs,
            app::read_log,
            app::news,
            app::test_java,
            app::create_shortcut,
            app::open_url,
            app::open_folder,
        ])
        .run(tauri::generate_context!())
        .expect("no se pudo iniciar AstroLauncher");
}
