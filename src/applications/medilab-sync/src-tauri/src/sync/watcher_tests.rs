use super::reconcile_watches;
use notify::{Error, EventHandler, RecursiveMode, Watcher, WatcherKind};
use std::collections::HashSet;
use std::path::{Path, PathBuf};

#[derive(Default)]
struct RecordingWatcher {
    watched: Vec<PathBuf>,
    unwatched: Vec<PathBuf>,
    watch_error: Option<Error>,
    unwatch_error: Option<Error>,
}

impl Watcher for RecordingWatcher {
    fn new<F: EventHandler>(_handler: F, _config: notify::Config) -> notify::Result<Self> {
        Ok(Self::default())
    }

    fn watch(&mut self, path: &Path, mode: RecursiveMode) -> notify::Result<()> {
        assert_eq!(mode, RecursiveMode::Recursive);
        self.watched.push(path.to_owned());
        self.watch_error.take().map_or(Ok(()), Err)
    }

    fn unwatch(&mut self, path: &Path) -> notify::Result<()> {
        self.unwatched.push(path.to_owned());
        self.unwatch_error.take().map_or(Ok(()), Err)
    }

    fn kind() -> WatcherKind {
        WatcherKind::NullWatcher
    }
}

#[test]
fn repeated_refresh_watches_a_shared_path_once_and_unwatches_the_last_binding() {
    let root = tempfile::tempdir().unwrap();
    let path = root.path().to_owned();
    let mut watcher = RecordingWatcher::default();
    let mut active = HashSet::new();

    for paths in [
        vec![path.clone(), path.clone()],
        vec![path.clone()],
        vec![path.clone()],
        vec![],
        vec![],
        vec![path.clone()],
    ] {
        reconcile_watches(
            &mut watcher,
            &mut active,
            paths.into_iter().collect(),
            false,
        )
        .unwrap();
    }

    assert_eq!(watcher.watched, vec![path.clone(), path.clone()]);
    assert_eq!(watcher.unwatched, vec![path.clone()]);
    assert_eq!(active, HashSet::from([path]));
}

#[test]
fn failed_watch_and_unwatch_are_retried() {
    let root = tempfile::tempdir().unwrap();
    let path = root.path().to_owned();
    let mut watcher = RecordingWatcher {
        watch_error: Some(Error::generic("watch failed")),
        ..Default::default()
    };
    let mut active = HashSet::new();
    let desired = HashSet::from([path.clone()]);

    assert!(reconcile_watches(&mut watcher, &mut active, desired.clone(), true).is_err());
    assert!(active.is_empty());
    reconcile_watches(&mut watcher, &mut active, desired, false).unwrap();
    assert_eq!(watcher.watched, vec![path.clone(), path.clone()]);

    watcher.unwatch_error = Some(Error::generic("unwatch failed"));
    reconcile_watches(&mut watcher, &mut active, HashSet::new(), false).unwrap();
    assert_eq!(active, HashSet::from([path.clone()]));
    watcher.unwatch_error = Some(Error::watch_not_found());
    reconcile_watches(&mut watcher, &mut active, HashSet::new(), false).unwrap();
    assert_eq!(watcher.unwatched, vec![path.clone(), path]);
    assert!(active.is_empty());
}

#[test]
fn missing_directory_is_retried_after_creation() {
    let root = tempfile::tempdir().unwrap();
    let path = root.path().join("later");
    let mut watcher = RecordingWatcher::default();
    let mut active = HashSet::new();
    let desired = HashSet::from([path.clone()]);

    reconcile_watches(&mut watcher, &mut active, desired.clone(), false).unwrap();
    assert!(watcher.watched.is_empty());
    assert!(active.is_empty());

    std::fs::create_dir(&path).unwrap();
    reconcile_watches(&mut watcher, &mut active, desired.clone(), false).unwrap();
    assert_eq!(watcher.watched, vec![path]);
    assert_eq!(active, desired);
}

#[test]
fn watch_refresh_runs_while_events_keep_arriving() {
    use notify::{Event, EventKind};
    use std::sync::mpsc;
    use std::time::{Duration, Instant};

    let debounce = Duration::from_millis(50);
    let (events_tx, events_rx) = mpsc::channel();
    let (refreshed_tx, refreshed_rx) = mpsc::channel();
    let (done_tx, done_rx) = mpsc::channel();
    let worker = std::thread::spawn(move || {
        super::consume_events(
            events_rx,
            debounce,
            || refreshed_tx.send(()).unwrap(),
            |_| {},
        );
        done_tx.send(()).unwrap();
    });

    let deadline = Instant::now() + Duration::from_secs(2);
    let refreshed = loop {
        // Backlog keeps recv_timeout from timing out even when the producer is unscheduled.
        for _ in 0..1_000 {
            events_tx.send(Ok(Event::new(EventKind::Any))).unwrap();
        }
        if refreshed_rx.try_recv().is_ok() {
            break true;
        }
        if Instant::now() >= deadline {
            break false;
        }
        std::thread::sleep(Duration::from_millis(1));
    };
    drop(events_tx);
    // Keep the refresh receiver alive while the consumer drains its queue.
    done_rx.recv_timeout(Duration::from_secs(5)).unwrap();
    worker.join().unwrap();
    assert!(
        refreshed,
        "watch refresh waited for a gap in filesystem events"
    );
}

#[test]
fn missing_active_directory_is_unwatched_and_watched_again_after_recreation() {
    let root = tempfile::tempdir().unwrap();
    let path = root.path().join("removable");
    std::fs::create_dir(&path).unwrap();
    let mut watcher = RecordingWatcher::default();
    let mut active = HashSet::new();
    let desired = HashSet::from([path.clone()]);

    reconcile_watches(&mut watcher, &mut active, desired.clone(), false).unwrap();
    std::fs::remove_dir(&path).unwrap();
    reconcile_watches(&mut watcher, &mut active, desired.clone(), false).unwrap();
    assert_eq!(watcher.unwatched, vec![path.clone()]);
    assert!(active.is_empty());

    std::fs::create_dir(&path).unwrap();
    reconcile_watches(&mut watcher, &mut active, desired.clone(), false).unwrap();
    assert_eq!(watcher.watched, vec![path.clone(), path]);
    assert_eq!(active, desired);
}
