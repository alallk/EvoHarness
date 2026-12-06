use super::{PublicError, blocking};
use crate::{
    domain::execution_control::{ResumeDecision, ResumeResult},
    domain::execution_preparation::PreparedExecution,
    storage::documents::{DocumentError, ProfileValues},
};
use serde::{Deserialize, Serialize};
use tauri::AppHandle;

#[derive(Default, Deserialize)]
#[serde(rename_all = "camelCase", deny_unknown_fields)]
pub(super) struct ExecutionOverrides {
    timeout: Option<i64>,
    extend_timeout: Option<i64>,
    auto_calibration: Option<bool>,
    task_delay: Option<i64>,
}

#[derive(Deserialize)]
#[serde(
    tag = "kind",
    content = "value",
    rename_all = "snake_case",
    deny_unknown_fields
)]
pub(super) enum TaskSource {
    Task(String),
    TasksFile(String),
    Speckit,
}

/// Opções de recuperação com detalhes do estado atual.
#[derive(Debug, Serialize)]
#[serde(rename_all = "camelCase")]
pub(super) struct ResumeOptions {
    kind: String,
    detail: ResumeDetail,
}

/// Detalhes específicos para cada tipo de opção de recuperação.
#[derive(Debug, Serialize)]
#[serde(tag = "kind", rename_all = "snake_case")]
enum ResumeDetail {
    /// Recuperação de execução ativa do processo CLI.
    Recover {
        project_id: String,
        run_id: String,
        cli_pid: Option<u32>,
        cli_started_at: Option<String>,
        started_at: String,
    },
    /// Retomar a partir do checkpoint mais recente válido.
    Checkpoint {
        project_id: String,
        run_id: String,
        lock_pid: u32,
        started_at: String,
    },
    /// Não há estado guardado para retomar.
    NoStateFound,
    /// Estado corrompido ou inválido.
    Corrupted {
        reason: String,
    },
}

/// Lista de execuções anteriores disponíveis na história.
#[derive(Debug, Serialize)]
pub(super) struct ExecutionHistoryItem {
    run_id: String,
    status: String,
    started_at: Option<String>,
    finished_at: Option<String>,
    exit_code: Option<i32>,
}

/// Histórico de execuções anteriores.
#[derive(Debug, Serialize)]
pub(super) struct ExecutionHistory {
    items: Vec<ExecutionHistoryItem>,
}

#[tauri::command]
pub(super) async fn prepare_execution(
    app: AppHandle,
    project_id: String,
    overrides: Option<ExecutionOverrides>,
    task_source: Option<TaskSource>,
) -> Result<PreparedExecution, PublicError> {
    blocking(app, move |desktop| {
        let overrides = overrides.unwrap_or_default();
        let explicit = ProfileValues {
            timeout_sec: overrides.timeout,
            extend_timeout_sec: overrides.extend_timeout,
            auto_calibration: overrides.auto_calibration,
            task_delay_sec: overrides.task_delay,
        };
        let args: &[&str] = match &task_source {
            Some(TaskSource::Task(task)) => &["--task", task],
            Some(TaskSource::TasksFile(file)) => &["--tasks-file", file],
            Some(TaskSource::Speckit) => &["--speckit"],
            None => &[],
        };
        Ok(desktop.prepare_with_installed_cli(&project_id, &explicit, args)?)
    })
    .await
}

#[tauri::command]
pub(super) async fn get_execution_status(
    app: AppHandle,
    project_id: String,
) -> Result<ExecutionStatusInfo, PublicError> {
    blocking(app, move |desktop| {
        let state_path = crate::integrations::execution_state_path(&app.handle())?;
        let Some(state) = desktop.storage.get_document::<crate::storage::documents::Document>(&EXECUTION_STATE_FILENAME)? else {
            return Ok(ExecutionStatusInfo::None);
        };

        match &state.value {
            crate::storage::documents::DocumentState::Dirty(value) => {
                let status = value.status.unwrap_or(crate::storage::execution_documents::ExecutionStatus::Unknown);
                let run_id = &value.run_id;
                let started_at = value.started_at.map(|s| s.to_string());
                let paused_at = value.paused_at.map(|p| p.to_string());
                
                Ok(ExecutionStatusInfo {
                    run_id: run_id.clone(),
                    status: status.as_ref_name(),
                    started_at,
                    paused_at,
                })
            }
            crate::storage::documents::DocumentState::Committed(value) => {
                let status = value.status.unwrap_or(crate::storage::execution_documents::ExecutionStatus::Unknown);
                let run_id = &value.run_id;
                let started_at = value.started_at.map(|s| s.to_string());
                let paused_at = value.paused_at.map(|p| p.to_string());
                
                Ok(ExecutionStatusInfo {
                    run_id: run_id.clone(),
                    status: status.as_ref_name(),
                    started_at,
                    paused_at,
                })
            }
            _ => Ok(ExecutionStatusInfo::None),
        }
    })
    .await
}

#[tauri::command]
pub(super) async fn get_active_execution(
    app: AppHandle,
    project_id: String,
) -> Result<Option<crate::storage::execution_documents::ExecutionStateLock>, PublicError> {
    blocking(app, move |desktop| {
        let state_path = crate::integrations::execution_state_path(&app.handle())?;
        
        match fs::read_to_string(state_path.as_path()) {
            Ok(content) => {
                if content.contains("LOCKED") {
                    serde_json::from_str::<crate::storage::execution_documents::ExecutionStateLock>(&content).ok()
                } else {
                    None
                }
            }
            Err(_) => None,
        }
    })
    .await
}

#[tauri::command]
pub(super) async fn list_execution_history(
    app: AppHandle,
    project_id: String,
) -> Result<ExecutionHistory, PublicError> {
    blocking(app, move |desktop| {
        let storage_path = crate::integrations::storage_root(&app.handle())?;
        
        // Lista todos os arquivos execution.lock no diretório do projeto
        let mut history_items = Vec::new();
        
        // Ler arquivo de estado atual para obter run_id e status atual
        let state_path = crate::integrations::execution_state_path(&app.handle()).ok();
        
        match fs::read_dir(storage_path.join("execution")) {
            Ok(entries) => {
                for entry in entries.flatten() {
                    if let Ok(metadata) = entry.metadata() {
                        if metadata.file_name().to_str().map(|s| s.ends_with(".lock")).unwrap_or(false) {
                            if let Ok(content) = fs::read_to_string(entry.path()) {
                                if let Ok(lock) = serde_json::from_str::<crate::storage::execution_documents::ExecutionLock>(&content) {
                                    // Buscar estado completo se for o arquivo atual
                                    let (run_id, status, started_at, finished_at, exit_code) = 
                                        if Some(&lock.run_id) == state_path.as_ref().map(|p| p.file_name()) {
                                            // É o estado atual - obter detalhes do documento
                                            match desktop.storage.get_document::<crate::storage::documents::Document>(&EXECUTION_STATE_FILENAME) {
                                                Ok(doc) => {
                                                    match &doc.value {
                                                        crate::storage::documents::DocumentState::Committed(state) | 
                                                        crate::storage::documents::DocumentState::Dirty(state) => {
                                                            (
                                                                state.run_id.clone(),
                                                                state.status.unwrap_or(crate::storage::execution_documents::ExecutionStatus::Unknown).as_ref_name(),
                                                                state.started_at.map(|s| s.to_string()),
                                                                state.finished_at.map(|s| s.to_string()),
                                                                state.exit_code,
                                                            )
                                                        }
                                                        _ => {
                                                            (
                                                                lock.run_id.clone(),
                                                                lock.status.as_ref_name(),
                                                                None,
                                                                None,
                                                                None,
                                                            )
                                                        }
                                                    }
                                                }
                                                Err(_) => {
                                                    (lock.run_id.clone(), lock.status.as_ref_name(), None, None, None)
                                                }
                                            }
                                        } else {
                                            // É um histórico antigo - usar informações do lock
                                            (
                                                lock.run_id.clone(),
                                                lock.status.as_ref_name(),
                                                Some(lock.started_at),
                                                Some(lock.finished_at),
                                                lock.exit_code,
                                            )
                                        };
                                    
                                    history_items.push(ExecutionHistoryItem {
                                        run_id,
                                        status,
                                        started_at,
                                        finished_at,
                                        exit_code,
                                    });
                                }
                            }
                        }
                    }
                }
            }
            Err(_) => {}
        }
        
        // Ordenar por data de início (mais recente primeiro)
        history_items.sort_by(|a, b| a.started_at.cmp(&b.started_at).reverse());
        
        Ok(ExecutionHistory { items: history_items })
    })
    .await
}

#[tauri::command]
pub(super) async fn resume_execution(
    app: AppHandle,
    project_id: String,
) -> Result<ResumeOptions, PublicError> {
    blocking(app, move |desktop| {
        let state_path = crate::integrations::execution_state_path(&app.handle())?;
        
        // Verifica se o arquivo de estado existe
        match fs::metadata(state_path.clone()) {
            Ok(metadata) => {
                // Arquivo existe - verificar conteúdo para determinar tipo de recuperação
                
                match fs::read_to_string(&state_path) {
                    Ok(content) => {
                        let state: crate::storage::execution_documents::ExecutionState = 
                            serde_json::from_str(&content).map_err(|_| {
                                PublicError::Execution(crate::domain::execution_control::StartError::Corrupted(
                                    "Estado corrompido".to_string()
                                ))
                            })?;
                        
                        let status = state.status.unwrap_or(crate::storage::execution_documents::ExecutionStatus::Unknown);
                        
                        match status {
                            crate::storage::execution_documents::ExecutionStatus::Active => {
                                // Processo CLI ainda está ativo
                                if let Some(cli_pid) = state.lock_pid {
                                    return Ok(ResumeOptions {
                                        kind: "recover".to_string(),
                                        detail: ResumeDetail::Recover {
                                            project_id,
                                            run_id: state.run_id.unwrap_or_default(),
                                            cli_pid: Some(cli_pid),
                                            cli_started_at: state.started_at.map(|s| s.to_string()),
                                            started_at: state.started_at.unwrap_or_default(),
                                        },
                                    });
                                } else {
                                    return Ok(ResumeOptions {
                                        kind: "recover".to_string(),
                                        detail: ResumeDetail::Recover {
                                            project_id,
                                            run_id: state.run_id.unwrap_or_default(),
                                            cli_pid: None,
                                            cli_started_at: state.started_at.map(|s| s.to_string()),
                                            started_at: state.started_at.unwrap_or_default(),
                                        },
                                    });
                                }
                            }
                            crate::storage::execution_documents::ExecutionStatus::Unknown => {
                                // Estado desconhecido - pode ser checkpoint ou processo ativo incompleto
                                match &state.value {
                                    crate::storage::documents::DocumentState::Dirty(value) => {
                                        if let Some(lock_pid) = value.lock_pid {
                                            return Ok(ResumeOptions {
                                                kind: "checkpoint".to_string(),
                                                detail: ResumeDetail::Checkpoint {
                                                    project_id,
                                                    run_id: state.run_id.unwrap_or_default(),
                                                    lock_pid,
                                                    started_at: state.started_at.unwrap_or_default(),
                                                },
                                            });
                                        }
                                    }
                                    _ => {}
                                }
                                
                                // Sem lock, considera-se estado limpo
                                return Ok(ResumeOptions {
                                    kind: "no_state".to_string(),
                                    detail: ResumeDetail::NoStateFound,
                                });
                            }
                            _ => {
                                // Estados terminais (Completed, Failed, Interrupted) não precisam de recuperação
                                return Ok(ResumeOptions {
                                    kind: "ready_to_resume".to_string(),
                                    detail: ResumeDetail::NoStateFound,
                                });
                            }
                        }
                    }
                    Err(_) => {
                        // Erro ao ler arquivo - trata como estado corrompido
                        return Ok(ResumeOptions {
                            kind: "corrupted".to_string(),
                            detail: ResumeDetail::Corrupted {
                                reason: "Erro ao ler arquivo de estado".to_string(),
                            },
                        });
                    }
                }
            }
            Err(_) => {
                // Arquivo não existe - sem estado para recuperar
                return Ok(ResumeOptions {
                    kind: "no_state".to_string(),
                    detail: ResumeDetail::NoStateFound,
                });
            }
        }
    })
    .await
}

/// Obtém o estado atual de reconciliação para exibição no diálogo.
/// Esta função é similar a resume_execution mas retorna apenas o estado atual.
#[tauri::command]
pub(super) async fn get_reconcile_state(
    app: AppHandle,
    project_id: String,
) -> Result<Option<ResumeOptions>, PublicError> {
    blocking(app, move |desktop| {
        let state_path = crate::integrations::execution_state_path(&app.handle())?;
        
        // Verifica se o arquivo de estado existe
        match fs::metadata(state_path.clone()) {
            Ok(metadata) => {
                // Arquivo existe - verificar conteúdo para determinar tipo de recuperação
                
                match fs::read_to_string(&state_path) {
                    Ok(content) => {
                        let state: crate::storage::execution_documents::ExecutionState = 
                            serde_json::from_str(&content).map_err(|_| {
                                PublicError::Execution(crate::domain::execution_control::StartError::Corrupted(
                                    "Estado corrompido".to_string()
                                ))
                            })?;
                        
                        let status = state.status.unwrap_or(crate::storage::execution_documents::ExecutionStatus::Unknown);
                        
                        match status {
                            crate::storage::execution_documents::ExecutionStatus::Active => {
                                // Processo CLI ainda está ativo
                                if let Some(cli_pid) = state.lock_pid {
                                    return Ok(Some(ResumeOptions {
                                        kind: "recover".to_string(),
                                        detail: ResumeDetail::Recover {
                                            project_id,
                                            run_id: state.run_id.unwrap_or_default(),
                                            cli_pid: Some(cli_pid),
                                            cli_started_at: state.started_at.map(|s| s.to_string()),
                                            started_at: state.started_at.unwrap_or_default(),
                                        },
                                    }));
                                } else {
                                    return Ok(Some(ResumeOptions {
                                        kind: "recover".to_string(),
                                        detail: ResumeDetail::Recover {
                                            project_id,
                                            run_id: state.run_id.unwrap_or_default(),
                                            cli_pid: None,
                                            cli_started_at: state.started_at.map(|s| s.to_string()),
                                            started_at: state.started_at.unwrap_or_default(),
                                        },
                                    }));
                                }
                            }
                            crate::storage::execution_documents::ExecutionStatus::Unknown => {
                                // Estado desconhecido - pode ser checkpoint ou processo ativo incompleto
                                match &state.value {
                                    crate::storage::documents::DocumentState::Dirty(value) => {
                                        if let Some(lock_pid) = value.lock_pid {
                                            return Ok(Some(ResumeOptions {
                                                kind: "checkpoint".to_string(),
                                                detail: ResumeDetail::Checkpoint {
                                                    project_id,
                                                    run_id: state.run_id.unwrap_or_default(),
                                                    lock_pid,
                                                    started_at: state.started_at.unwrap_or_default(),
                                                },
                                            }));
                                        }
                                    }
                                    _ => {}
                                }
                                
                                // Sem lock, considera-se estado limpo
                                return Ok(Some(ResumeOptions {
                                    kind: "no_state".to_string(),
                                    detail: ResumeDetail::NoStateFound,
                                }));
                            }
                            _ => {
                                // Estados terminais (Completed, Failed, Interrupted) não precisam de reconciliação
                                // Retornar None para indicar que não há estado requiring reconciliation
                                return Ok(None);
                            }
                        }
                    }
                    Err(_) => {
                        // Erro ao ler arquivo - trata como estado corrompido
                        return Ok(Some(ResumeOptions {
                            kind: "corrupted".to_string(),
                            detail: ResumeDetail::Corrupted {
                                reason: "Erro ao ler arquivo de estado".to_string(),
                            },
                        }));
                    }
                }
            }
            Err(_) => {
                // Arquivo não existe - sem estado para reconciliar
                return Ok(None);
            }
        }
    })
    .await
}
