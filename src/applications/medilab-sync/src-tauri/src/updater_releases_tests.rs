use super::{latest_windows_release, windows_installer_url};
use semver::Version;

#[test]
fn chooses_newest_stable_sync_release_with_a_windows_installer() {
    let json = r#"[
        {"tag_name":"mobile-v9.0.0","draft":false,"prerelease":false,"assets":[]},
        {"tag_name":"filesync-v1.0.0","draft":true,"prerelease":false,"assets":[{"name":"medilab-sync-windows-x64-setup.exe"}]},
        {"tag_name":"filesync-v0.3.0-beta.1","draft":false,"prerelease":true,"assets":[{"name":"medilab-sync-windows-x64-setup.exe"}]},
        {"tag_name":"filesync-v0.3.0","draft":false,"prerelease":false,"assets":[]},
        {"tag_name":"filesync-v0.2.2","draft":false,"prerelease":false,"assets":[{"name":"medilab-sync-windows-x64-setup.exe"}]},
        {"tag_name":"filesync-v0.2.10","draft":false,"prerelease":false,"assets":[{"name":"medilab-sync-windows-x64-setup.exe","browser_download_url":"https://example.com/untrusted.exe"}]}
    ]"#;
    let releases: Vec<super::Release> = serde_json::from_str(json).unwrap();
    let current = Version::parse("0.2.1").unwrap();
    let next = latest_windows_release(&releases, &current).unwrap();
    assert_eq!(next.to_string(), "0.2.10");
    assert!(latest_windows_release(&releases, &next).is_none());
    assert_eq!(
        windows_installer_url(&next),
        "https://github.com/SoltuneMontepre/medilab/releases/download/filesync-v0.2.10/medilab-sync-windows-x64-setup.exe"
    );
}
