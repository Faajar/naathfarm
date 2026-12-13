//! Zero-World Selective Replication Filter.
//!
//! Unlike full headless clients that retain 2,000-100,000 parts, meshes, textures,
//! sounds, fonts, animations, and LocalScript bytecodes in memory, `SelectiveState`
//! drops every visual/audio/geometry/UI class at ingest time and keeps ONLY:
//! - RemoteEvent / RemoteFunction handle map (name -> network referent ID)
//! - LocalPlayer attributes (Power, Level, Spirit, etc.)
//! - Compact gameplay data payload (gems, owned heroes, story progress)

use serde::{Deserialize, Serialize};
use serde_json::Value;
use std::collections::HashMap;

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
pub enum RemoteKind {
    RemoteEvent,
    RemoteFunction,
    UnreliableRemoteEvent,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct RemoteHandle {
    pub id: u64,
    pub name: String,
    pub kind: RemoteKind,
}

/// Returns true if a Roblox class should be discarded immediately on replication.
#[inline]
pub fn should_drop_class(class_name: &str) -> bool {
    !matches!(
        class_name,
        "DataModel"
            | "Players"
            | "Player"
            | "ReplicatedStorage"
            | "Folder"
            | "RemoteEvent"
            | "RemoteFunction"
            | "UnreliableRemoteEvent"
            | "IntValue"
            | "NumberValue"
            | "StringValue"
            | "BoolValue"
    )
}

/// Returns true if a property on an accepted class is worth keeping.
#[inline]
pub fn should_keep_property(prop_name: &str) -> bool {
    matches!(
        prop_name,
        "Name" | "Parent" | "Value" | "UserId" | "DisplayName" | "AttributesSerialize"
    )
}

#[derive(Debug, Default, Clone, Serialize, Deserialize)]
pub struct SelectiveState {
    pub remotes: HashMap<String, RemoteHandle>,
    pub attributes: HashMap<String, Value>,
    pub gameplay_data: HashMap<String, Value>,
    pub dropped_nodes: u64,
    pub kept_nodes: u64,
}

impl SelectiveState {
    /// Ingest a replicated node header; visual/geometry/script classes are dropped in O(1).
    pub fn ingest_node(&mut self, id: u64, class_name: &str, name: &str) -> bool {
        if should_drop_class(class_name) {
            self.dropped_nodes += 1;
            return false;
        }
        self.kept_nodes += 1;
        let kind = match class_name {
            "RemoteEvent" => Some(RemoteKind::RemoteEvent),
            "RemoteFunction" => Some(RemoteKind::RemoteFunction),
            "UnreliableRemoteEvent" => Some(RemoteKind::UnreliableRemoteEvent),
            _ => None,
        };
        if let Some(kind) = kind {
            self.remotes.insert(
                name.to_string(),
                RemoteHandle {
                    id,
                    name: name.to_string(),
                    kind,
                },
            );
        }
        true
    }

    pub fn set_attribute(&mut self, key: impl Into<String>, value: Value) {
        self.attributes.insert(key.into(), value);
    }

    pub fn merge_gameplay_data(&mut self, obj: &serde_json::Map<String, Value>) {
        for (k, v) in obj {
            self.gameplay_data.insert(k.clone(), v.clone());
        }
    }

    /// Approximate heap bytes retained by this session's SelectiveState.
    pub fn approx_bytes(&self) -> usize {
        let remote_bytes: usize = self.remotes.values().map(|r| r.name.len() + 32).sum();
        let attr_bytes: usize = self.attributes.iter().map(|(k, _)| k.len() + 48).sum();
        let data_bytes: usize = self.gameplay_data.iter().map(|(k, _)| k.len() + 48).sum();
        256 + remote_bytes + attr_bytes + data_bytes
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn drops_bloat_and_keeps_remotes() {
        let mut st = SelectiveState::default();
        assert!(!st.ingest_node(1, "Part", "Baseplate"));
        assert!(!st.ingest_node(2, "MeshPart", "Tree"));
        assert!(!st.ingest_node(3, "LocalScript", "StoryUI"));
        assert!(!st.ingest_node(4, "ImageLabel", "Icon"));
        assert!(st.ingest_node(5, "RemoteFunction", "Story"));
        assert!(st.ingest_node(6, "RemoteEvent", "Data"));
        assert_eq!(st.dropped_nodes, 4);
        assert_eq!(st.kept_nodes, 2);
        assert_eq!(st.remotes.len(), 2);
        assert!(st.approx_bytes() < 1024);
    }
}
