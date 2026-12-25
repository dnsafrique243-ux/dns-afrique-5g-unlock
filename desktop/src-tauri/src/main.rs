// Lance l'agent local (backend Python) puis ouvre la fenêtre sur son interface.
// Nécessite Python 3.11+ installé une seule fois sur le poste Windows.
#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

use std::process::{Child, Command};
use std::sync::Mutex;
use tauri::Manager;

struct AgentHandle(Mutex<Option<Child>>);

fn main() {
    tauri::Builder::default()
        .setup(|app| {
            let child = Command::new("python")
                .args(["-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8000"])
                .current_dir(
                    app.path_resolver()
                        .resolve_resource("backend")
                        .expect("dossier backend introuvable"),
                )
                .spawn()
                .expect("Python 3.11+ doit être installé (python.org) pour lancer l'agent.");
            app.manage(AgentHandle(Mutex::new(Some(child))));
            Ok(())
        })
        .on_window_event(|event| {
            if let tauri::WindowEvent::Destroyed = event.event() {
                if let Some(handle) = event.window().app_handle().try_state::<AgentHandle>() {
                    if let Some(mut child) = handle.0.lock().unwrap().take() {
                        let _ = child.kill(); // arrête l'agent quand la fenêtre se ferme
                    }
                }
            }
        })
        .run(tauri::generate_context!())
        .expect("erreur au lancement de l'application");
}
