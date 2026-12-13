//! AES-256-GCM secret vault and flexible account line parser (`cookie`, `usn:cookie`, `usn:pw:cookie`).

use aes_gcm::{
    aead::{Aead, KeyInit},
    Aes256Gcm, Nonce,
};
use base64::{engine::general_purpose::STANDARD as B64, Engine};
use rand::RngCore;
use sha2::{Digest, Sha256};

use crate::{NaathError, Result};

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct ParsedAccount {
    pub label: String,
    pub cookie: String,
}

/// Parse flexible account formats:
/// - `_|WARNING:-DO-NOT-SHARE-THIS...` -> auto-labeled `acc_001`
/// - `usn:_|WARNING:...`               -> label=`usn`, cookie=`_|WARNING:...`
/// - `usn:pw:_|WARNING:...`            -> label=`usn`, password discarded, cookie=`_|WARNING:...`
/// - `usn|pw|cookie` or `usn:pw:cookie`
pub fn parse_account_line(raw: &str, auto_index: usize) -> Option<ParsedAccount> {
    let line = raw.trim();
    if line.is_empty() || line.starts_with('#') {
        return None;
    }

    const MARKER: &str = "_|WARNING:";
    if let Some(idx) = line.find(MARKER) {
        let cookie = line[idx..].trim().to_string();
        let prefix = line[..idx].trim_end_matches([':', '|', ';', ',', ' ', '\t']);
        let label = if prefix.is_empty() {
            format!("acc_{auto_index:04}")
        } else {
            let first = prefix
                .split([':', '|', ';'])
                .next()
                .map(str::trim)
                .unwrap_or("");
            if first.is_empty() {
                format!("acc_{auto_index:04}")
            } else {
                first.chars().take(64).collect()
            }
        };
        return Some(ParsedAccount { label, cookie });
    }

    let sep = if line.contains(':') {
        Some(':')
    } else if line.contains('|') {
        Some('|')
    } else if line.contains(';') {
        Some(';')
    } else {
        None
    };

    if let Some(s) = sep {
        let parts: Vec<&str> = line.split(s).map(str::trim).filter(|p| !p.is_empty()).collect();
        return match parts.len() {
            0 => None,
            1 => Some(ParsedAccount {
                label: format!("acc_{auto_index:04}"),
                cookie: parts[0].to_string(),
            }),
            2 => Some(ParsedAccount {
                label: parts[0].chars().take(64).collect(),
                cookie: parts[1].to_string(),
            }),
            _ => Some(ParsedAccount {
                label: parts[0].chars().take(64).collect(),
                cookie: parts[parts.len() - 1].to_string(),
            }),
        };
    }

    if line.len() < 8 {
        return None;
    }
    Some(ParsedAccount {
        label: format!("acc_{auto_index:04}"),
        cookie: line.to_string(),
    })
}

pub fn cookie_fingerprint(cookie: &str) -> String {
    let digest = Sha256::digest(cookie.trim().as_bytes());
    let mut out = String::with_capacity(10);
    for b in &digest[..5] {
        out.push_str(&format!("{b:02x}"));
    }
    out
}

pub struct SecretVault {
    cipher: Aes256Gcm,
}

impl SecretVault {
    pub fn from_passphrase(passphrase: &str) -> Self {
        let key = Sha256::digest(passphrase.as_bytes());
        Self {
            cipher: Aes256Gcm::new(&key),
        }
    }

    pub fn random() -> Self {
        let mut key = [0u8; 32];
        rand::thread_rng().fill_bytes(&mut key);
        Self {
            cipher: Aes256Gcm::new(&key.into()),
        }
    }

    pub fn encrypt(&self, plaintext: &str) -> Result<String> {
        let mut nonce_bytes = [0u8; 12];
        rand::thread_rng().fill_bytes(&mut nonce_bytes);
        let ct = self
            .cipher
            .encrypt(Nonce::from_slice(&nonce_bytes), plaintext.trim().as_bytes())
            .map_err(|e| NaathError::Crypto(e.to_string()))?;
        let mut blob = Vec::with_capacity(12 + ct.len());
        blob.extend_from_slice(&nonce_bytes);
        blob.extend_from_slice(&ct);
        Ok(B64.encode(blob))
    }

    pub fn decrypt(&self, token: &str) -> Result<String> {
        let blob = B64
            .decode(token.trim())
            .map_err(|e| NaathError::Crypto(e.to_string()))?;
        if blob.len() < 13 {
            return Err(NaathError::Crypto("ciphertext too short".into()));
        }
        let (nonce_bytes, ct) = blob.split_at(12);
        let pt = self
            .cipher
            .decrypt(Nonce::from_slice(nonce_bytes), ct)
            .map_err(|e| NaathError::Crypto(e.to_string()))?;
        String::from_utf8(pt).map_err(|e| NaathError::Crypto(e.to_string()))
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn parses_all_cookie_formats_and_discards_password() {
        let a = parse_account_line("user1:_|WARNING:-DO-NOT-SHARE-AAA", 1).unwrap();
        assert_eq!(a.label, "user1");
        assert_eq!(a.cookie, "_|WARNING:-DO-NOT-SHARE-AAA");

        let b = parse_account_line("user2:SuperSecretPw:_|WARNING:-DO-NOT-SHARE-BBB", 2).unwrap();
        assert_eq!(b.label, "user2");
        assert_eq!(b.cookie, "_|WARNING:-DO-NOT-SHARE-BBB");
        assert!(!b.cookie.contains("SuperSecretPw"));

        let c = parse_account_line("_|WARNING:-DO-NOT-SHARE-CCC", 3).unwrap();
        assert_eq!(c.label, "acc_0003");
        assert_eq!(c.cookie, "_|WARNING:-DO-NOT-SHARE-CCC");
    }

    #[test]
    fn vault_roundtrip() {
        let v = SecretVault::random();
        let raw = "_|WARNING:-DO-NOT-SHARE-TEST-COOKIE";
        let enc = v.encrypt(raw).unwrap();
        assert_ne!(enc, raw);
        assert_eq!(v.decrypt(&enc).unwrap(), raw);
    }
}
