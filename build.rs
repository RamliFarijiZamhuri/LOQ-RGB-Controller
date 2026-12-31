fn main() {
    slint_build::compile("ui/main.slint").expect("failed to compile Slint UI");
    if std::env::var_os("CARGO_CFG_WINDOWS").is_some() {
        println!("cargo:rerun-if-changed=assets/app_icon.ico");
        let mut res = winresource::WindowsResource::new();
        res.set_icon("assets/app_icon.ico");
        res.compile()
            .expect("failed to compile Windows icon resource");
    }
}
