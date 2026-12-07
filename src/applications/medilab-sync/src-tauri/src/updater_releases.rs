use semver::Version;
use serde::Deserialize;
use std::time::Duration;

const WINDOWS_INSTALLER: &str = "medilab-sync-windows-x64-setup.exe";
const RELEASE_REPO: &str = "SoltuneMontepre/medilab";
const RELEASE_TAG_PREFIX: &str = "filesync-v";

#[derive(Deserialize)]
struct Release {
    tag_name: String,
    draft: bool,
    prerelease: bool,
    assets: Vec<Asset>,
}

#[derive(Deserialize)]
struct Asset {
    name: String,
}

fn latest_windows_release(releases: &[Release], current: &Version) -> Option<Version> {
    releases
        .iter()
        .filter(|release| !release.draft && !release.prerelease)
        .filter(|release| {
            release
                .assets
                .iter()
                .any(|asset| asset.name == WINDOWS_INSTALLER)
        })
        .filter_map(|release| {
            Version::parse(release.tag_name.strip_prefix(RELEASE_TAG_PREFIX)?).ok()
        })
        .filter(|version| version.pre.is_empty() && version.cmp_precedence(current).is_gt())
        .max_by(Version::cmp_precedence)
}

fn windows_installer_url(version: &Version) -> String {
    format!("https://github.com/{RELEASE_REPO}/releases/download/{RELEASE_TAG_PREFIX}{version}/{WINDOWS_INSTALLER}")
}

pub(super) fn supported() -> bool {
    cfg!(all(target_os = "windows", target_arch = "x86_64"))
}

pub(super) async fn check(current: &Version) -> reqwest::Result<Option<Version>> {
    let releases: Vec<Release> = reqwest::Client::builder()
        .redirect(reqwest::redirect::Policy::none())
        .timeout(Duration::from_secs(10))
        .build()?
        .get(format!(
            "https://api.github.com/repos/{RELEASE_REPO}/releases?per_page=100"
        ))
        .header(reqwest::header::USER_AGENT, "MediLab-Sync")
        .send()
        .await?
        .error_for_status()?
        .json()
        .await?;
    Ok(latest_windows_release(&releases, current))
}

pub(super) fn download_url(version: &str, current: &Version) -> Option<String> {
    let version = Version::parse(version).ok()?;
    (supported() && version.pre.is_empty() && version.cmp_precedence(current).is_gt())
        .then(|| windows_installer_url(&version))
}

#[cfg(test)]
#[path = "updater_releases_tests.rs"]
mod tests;
