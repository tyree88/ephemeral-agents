//! Private adapter for the trusted Python host. No storage or provider access.

use ephemeral_authorization::{
    Decision, Denial, Input, MetadataAssignment, Phase, State, Transition,
};
use pyo3::exceptions::PyValueError;
use pyo3::prelude::*;

#[pyfunction]
#[pyo3(signature = (phase, worker, action, resource, now, assignment))]
fn evaluate(
    phase: &str,
    worker: Option<&str>,
    action: &str,
    resource: &str,
    now: f64,
    assignment: Option<(&str, &str, &str, &str, f64)>,
) -> PyResult<(&'static str, bool)> {
    let phase = match phase {
        "invoke" => Phase::Invoke,
        "release" => Phase::Release,
        _ => return Err(PyValueError::new_err("Invalid metadata phase")),
    };
    let assignment = match assignment {
        None => None,
        Some((worker, recipient, resource, state, deadline)) => Some(MetadataAssignment {
            worker,
            recipient,
            resource,
            state: match state {
                "active" => State::Active,
                "cancelled" => State::Cancelled,
                "completed" => State::Completed,
                "expired" => State::Expired,
                _ => return Err(PyValueError::new_err("Invalid assignment state")),
            },
            deadline,
        }),
    };

    let decision = ephemeral_authorization::evaluate(Input {
        phase,
        // A missing proof cannot match any valid worker or recipient alias.
        verified_worker: worker.unwrap_or_default(),
        action,
        resource,
        now,
        assignment,
    });
    let (reason, transition) = match decision {
        Decision::Allow => return Ok(("approved", false)),
        Decision::Deny { reason, transition } => (reason, transition),
    };
    let reason = match reason {
        Denial::UnknownAssignment => "unknown_assignment",
        Denial::WrongRecipient => "wrong_recipient",
        Denial::WrongWorker => "wrong_worker",
        Denial::Cancelled => "cancelled",
        Denial::Completed => "completed",
        Denial::Expired => "expired",
        Denial::OutsideAssignment => "outside_assignment",
        Denial::InvalidTime => "invalid_time",
        Denial::InvalidAssignment => "invalid_assignment",
    };
    Ok((reason, transition == Some(Transition::Expire)))
}

#[pymodule]
fn _ephemeral_authorization(module: &Bound<'_, PyModule>) -> PyResult<()> {
    module.add_function(wrap_pyfunction!(evaluate, module)?)
}
