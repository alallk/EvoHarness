use std::{
    io::Read,
    process::{Command, Stdio},
    sync::mpsc::{self, TryRecvError},
    thread,
    time::{Duration, Instant},
};

const MAX_OUTPUT: u64 = 64 * 1024;

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub(crate) enum ProcessError {
    Spawn,
    Failed,
    Timeout,
    Output,
}

pub(crate) fn run(command: &mut Command, timeout: Duration) -> Result<Vec<u8>, ProcessError> {
    run_with_input(command, timeout, None)
}

pub(crate) fn run_with_input(
    command: &mut Command,
    timeout: Duration,
    input: Option<Vec<u8>>,
) -> Result<Vec<u8>, ProcessError> {
    command
        .stdin(if input.is_some() {
            Stdio::piped()
        } else {
            Stdio::null()
        })
        .stdout(Stdio::piped())
        .stderr(Stdio::null());
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        command.creation_flags(0x08000000); // CREATE_NO_WINDOW
    }
    let mut child = command.spawn().map_err(|_| ProcessError::Spawn)?;
    if let Some(bytes) = input {
        let mut stdin = child.stdin.take().expect("piped input");
        thread::spawn(move || {
            use std::io::Write;
            let _ = stdin.write_all(&bytes);
        });
    }
    let stdout = child.stdout.take().expect("stdout is piped");
    let (sender, receiver) = mpsc::channel();
    thread::spawn(move || {
        let mut bytes = Vec::new();
        let result = stdout
            .take(MAX_OUTPUT + 1)
            .read_to_end(&mut bytes)
            .map_err(|_| ProcessError::Output)
            .and_then(|count| {
                if count as u64 > MAX_OUTPUT {
                    Err(ProcessError::Output)
                } else {
                    Ok(bytes)
                }
            });
        let _ = sender.send(result);
    });
    let start = Instant::now();
    let mut output = None;
    let result = loop {
        if output.is_none() {
            match receiver.try_recv() {
                Ok(Ok(bytes)) => output = Some(bytes),
                Ok(Err(error)) => break Err(error),
                Err(TryRecvError::Disconnected) => break Err(ProcessError::Output),
                Err(TryRecvError::Empty) => {}
            }
        }
        match child.try_wait() {
            Ok(Some(status)) if !status.success() => break Err(ProcessError::Failed),
            Ok(Some(_)) if output.is_some() => break Ok(output.expect("stdout was received")),
            Err(_) => break Err(ProcessError::Failed),
            _ => {}
        }
        if start.elapsed() >= timeout {
            break Err(ProcessError::Timeout);
        }
        thread::sleep(Duration::from_millis(5));
    };
    if result.is_err() {
        let _ = child.kill();
        let _ = child.wait();
    }
    result
}
