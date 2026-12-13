use notify::{Error, ErrorKind, Event, EventKind, RecursiveMode, Watcher};
use std::collections::{HashMap, HashSet};
use std::io::ErrorKind as IoErrorKind;
use std::path::{Path, PathBuf};
use std::sync::mpsc::{Receiver, RecvTimeoutError};
use std::time::{Duration, Instant};

pub(super) fn reconcile_watches<W: Watcher>(
    watcher: &mut W,
    active: &mut HashSet<PathBuf>,
    desired: HashSet<PathBuf>,
    strict: bool,
) -> notify::Result<()> {
    active.retain(|path| {
        if desired.contains(path) && !directory_removed(path) {
            return true;
        }
        match watcher.unwatch(path) {
            Ok(()) => false,
            Err(err) if matches!(err.kind, ErrorKind::WatchNotFound) => false,
            Err(err) => {
                tracing::debug!("unwatch {}: {err}", path.display());
                true
            }
        }
    });

    for path in desired {
        if active.contains(&path) {
            continue;
        }
        // PollWatcher có thể trả Ok dù thư mục chưa tồn tại.
        let result = if path.is_dir() {
            watcher.watch(&path, RecursiveMode::Recursive)
        } else {
            Err(Error::path_not_found())
        };
        match result {
            Ok(()) => {
                active.insert(path);
            }
            Err(err) if strict => return Err(err.add_path(path)),
            Err(err) => tracing::debug!("watch {}: {err}", path.display()),
        }
    }
    Ok(())
}

fn directory_removed(path: &Path) -> bool {
    match path.metadata() {
        Ok(metadata) => !metadata.is_dir(),
        Err(err) => err.kind() == IoErrorKind::NotFound,
    }
}

pub(super) fn consume_events(
    rx: Receiver<notify::Result<Event>>,
    debounce: Duration,
    mut refresh: impl FnMut(),
    mut handle_path: impl FnMut(&Path),
) {
    let mut pending: HashMap<PathBuf, Instant> = HashMap::new();
    let mut next_refresh = Instant::now() + debounce;
    let mut next_path = None;
    loop {
        let deadline = next_refresh.min(next_path.unwrap_or(next_refresh));
        match rx.recv_timeout(deadline.saturating_duration_since(Instant::now())) {
            Ok(Ok(event)) => {
                if matches!(
                    event.kind,
                    EventKind::Create(_) | EventKind::Modify(_) | EventKind::Remove(_)
                ) {
                    for path in event.paths {
                        pending.insert(path, Instant::now());
                    }
                }
            }
            Ok(Err(err)) => tracing::warn!("watcher error: {err}"),
            Err(RecvTimeoutError::Timeout) => {}
            Err(RecvTimeoutError::Disconnected) => break,
        }
        if Instant::now() >= next_refresh {
            refresh();
            next_refresh = Instant::now() + debounce;
        }
        let now = Instant::now();
        let mut ready = Vec::new();
        next_path = None;
        pending.retain(|path, seen| {
            let due = *seen + debounce;
            if due <= now {
                ready.push(path.clone());
                return false;
            }
            next_path = Some(next_path.map_or(due, |next: Instant| next.min(due)));
            true
        });
        for path in ready {
            handle_path(&path);
        }
    }
}

#[cfg(test)]
#[path = "watcher_tests.rs"]
mod tests;
