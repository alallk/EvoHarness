use crate::storage::atomic::Revision;
use std::{collections::HashMap, path::PathBuf, sync::Mutex};
use time::{Duration, OffsetDateTime};
use uuid::Uuid;

#[derive(Clone, Copy, PartialEq, Eq)]
pub enum Action {
    Execute,
    ImportProfile,
    ExportProfile,
    ExportProfileWithSecrets,
    RemoveProject,
    Restore,
}

#[derive(Clone, PartialEq, Eq)]
pub struct Binding {
    pub action: Action,
    pub scope: String,
    pub destination: PathBuf,
    pub revision: Option<Revision>,
    pub content: Option<Revision>,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct InvalidProposal;

struct Proposal<T> {
    binding: Binding,
    expires: OffsetDateTime,
    payload: T,
}

pub struct Consent<T> {
    pending: Mutex<HashMap<Uuid, Proposal<T>>>,
}

impl<T> Default for Consent<T> {
    fn default() -> Self {
        Self {
            pending: Mutex::new(HashMap::new()),
        }
    }
}

impl<T> Consent<T> {
    pub fn propose(
        &self,
        binding: Binding,
        payload: T,
        now: OffsetDateTime,
    ) -> Result<Uuid, InvalidProposal> {
        let mut pending = self.pending.lock().map_err(|_| InvalidProposal)?;
        pending.retain(|_, proposal| proposal.expires > now);
        if pending.len() >= 128 {
            return Err(InvalidProposal);
        }
        let id = Uuid::new_v4();
        pending.insert(
            id,
            Proposal {
                binding,
                expires: now + Duration::minutes(5),
                payload,
            },
        );
        Ok(id)
    }

    pub fn active_selections<U>(
        &self,
        now: OffsetDateTime,
        select: impl Fn(&T) -> Option<U>,
    ) -> Result<Vec<U>, InvalidProposal> {
        let mut pending = self.pending.lock().map_err(|_| InvalidProposal)?;
        pending.retain(|_, proposal| proposal.expires > now);
        Ok(pending
            .values()
            .filter_map(|proposal| select(&proposal.payload))
            .collect())
    }

    pub fn cancel(&self, id: Uuid) -> Result<(), InvalidProposal> {
        self.pending
            .lock()
            .map_err(|_| InvalidProposal)?
            .remove(&id);
        Ok(())
    }

    pub fn confirm(
        &self,
        id: Uuid,
        now: OffsetDateTime,
        observe: impl FnOnce(&Binding, &T) -> Result<Binding, InvalidProposal>,
    ) -> Result<T, InvalidProposal> {
        let proposal = self
            .pending
            .lock()
            .map_err(|_| InvalidProposal)?
            .remove(&id)
            .ok_or(InvalidProposal)?;
        if proposal.expires <= now
            || observe(&proposal.binding, &proposal.payload)? != proposal.binding
        {
            return Err(InvalidProposal);
        }
        Ok(proposal.payload)
    }
}
