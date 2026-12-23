// Evita que se abra una consola adicional en Windows en las compilaciones finales.
#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

fn main() {
    astrolauncher_lib::run()
}
