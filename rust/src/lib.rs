//! One metadata.read decision from facts supplied by a trusted host.
//! The host serializes each evaluation and its transition with closure,
//! then obtains fresh facts for the next phase. Never reuse an allow.

#![no_std]
#![forbid(unsafe_code)]

#[cfg(test)]
mod tests;

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Phase {
    Invoke,
    Release,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum State {
    Active,
    Cancelled,
    Completed,
    Expired,
}

/// The only operation the reference host can approve is metadata.read.
#[derive(Clone, Copy)]
pub struct MetadataAssignment<'a> {
    pub worker: &'a str,
    pub recipient: &'a str,
    pub resource: &'a str,
    pub state: State,
    pub deadline: f64,
}

#[derive(Clone, Copy)]
pub struct Input<'a> {
    pub phase: Phase,
    pub verified_worker: &'a str,
    pub action: &'a str,
    pub resource: &'a str,
    /// Finite seconds in the same trusted clock domain as the deadline.
    pub now: f64,
    pub assignment: Option<MetadataAssignment<'a>>,
}

/// Restricted reasons for the host. Callers receive a generic denial.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Denial {
    UnknownAssignment,
    WrongRecipient,
    WrongWorker,
    Cancelled,
    Completed,
    Expired,
    OutsideAssignment,
    InvalidTime,
    InvalidAssignment,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Transition {
    Expire,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
#[must_use]
pub enum Decision {
    Allow,
    Deny {
        reason: Denial,
        transition: Option<Transition>,
    },
}

fn deny(reason: Denial) -> Decision {
    Decision::Deny {
        reason,
        transition: None,
    }
}

// Match Request's canonical ASCII aliases. Never normalize a provider target.
fn valid_alias(value: &str) -> bool {
    let alnum = |b: u8| b.is_ascii_lowercase() || b.is_ascii_digit();
    (1..=64).contains(&value.len())
        && alnum(value.as_bytes()[0])
        && value.bytes().all(|b| alnum(b) || matches!(b, b'_' | b'-'))
}

/// Mirror Authority.authorize, including which denials precede lazy expiry.
pub fn evaluate(input: Input<'_>) -> Decision {
    let Some(grant) = input.assignment else {
        return deny(Denial::UnknownAssignment);
    };
    if input.phase == Phase::Release && input.verified_worker != grant.recipient {
        return deny(Denial::WrongRecipient);
    }
    if input.verified_worker != grant.worker {
        return deny(Denial::WrongWorker);
    }
    if grant.recipient != grant.worker || !valid_alias(grant.worker) || !valid_alias(grant.resource)
    {
        return deny(Denial::InvalidAssignment);
    }

    match grant.state {
        State::Cancelled => return deny(Denial::Cancelled),
        State::Completed => return deny(Denial::Completed),
        State::Expired => return deny(Denial::Expired),
        State::Active => {}
    }
    if !input.now.is_finite() || !grant.deadline.is_finite() {
        return deny(Denial::InvalidTime);
    }
    if input.now >= grant.deadline {
        return Decision::Deny {
            reason: Denial::Expired,
            transition: Some(Transition::Expire),
        };
    }
    if input.action != "metadata.read" || input.resource != grant.resource {
        return deny(Denial::OutsideAssignment);
    }
    Decision::Allow
}
