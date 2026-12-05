use crate::storage::documents::{Profile, ProfileOption, Scope};
use serde::Serialize;
use std::collections::BTreeMap;

#[derive(Serialize)]
#[serde(rename_all = "camelCase")]
pub struct PublicProfile<'a> {
    pub scope: Scope,
    pub options: BTreeMap<&'a str, PublicOption<'a>>,
    pub secrets: BTreeMap<&'a str, bool>,
}

#[derive(Serialize)]
pub struct PublicOption<'a> {
    pub value: &'a crate::storage::documents::OptionValue,
    pub active: bool,
}

pub fn profile(value: &Profile) -> PublicProfile<'_> {
    PublicProfile {
        scope: value.scope,
        options: value
            .options
            .iter()
            .map(|(key, ProfileOption { value, active })| {
                (
                    key.as_str(),
                    PublicOption {
                        value,
                        active: *active,
                    },
                )
            })
            .collect(),
        secrets: value
            .secrets
            .keys()
            .map(|key| (key.as_str(), true))
            .collect(),
    }
}
