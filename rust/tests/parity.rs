//! Only this test invokes Python. No Python interpreter is linked into the library.

use ephemeral_authorization::{
    evaluate, Decision, Denial, Input, MetadataAssignment, Phase, State, Transition,
};
use std::collections::HashSet;
use std::process::Command;

fn expected(decision: &str, reason: &str, transition: &str) -> Decision {
    if (decision, reason, transition) == ("allow", "approved", "-") {
        return Decision::Allow;
    }
    assert_eq!(decision, "deny");
    Decision::Deny {
        reason: match reason {
            "unknown_assignment" => Denial::UnknownAssignment,
            "wrong_worker" => Denial::WrongWorker,
            "wrong_recipient" => Denial::WrongRecipient,
            "cancelled" => Denial::Cancelled,
            "completed" => Denial::Completed,
            "expired" => Denial::Expired,
            "outside_assignment" => Denial::OutsideAssignment,
            _ => panic!("Unexpected Python reason {reason}"),
        },
        transition: match transition {
            "-" => None,
            "expired" => Some(Transition::Expire),
            _ => panic!("Unexpected Python transition {transition}"),
        },
    }
}

#[test]
fn decisions_match_python_authority() {
    let output = Command::new("python3")
        .args(["-B", "tests/reference.py"])
        .output()
        .expect("Python 3 is required for the parity test");
    assert!(
        output.status.success(),
        "{}",
        String::from_utf8_lossy(&output.stderr)
    );
    let cases = String::from_utf8(output.stdout).unwrap();
    let mut inputs = HashSet::new();
    for line in cases.lines() {
        // Deliberately keep whitespace in targets such as "alpha ".
        let fields: Vec<_> = line.split('\t').collect();
        let [phase, state, worker, approved, caller, action, target, now, deadline, decision, reason, transition] =
            <[&str; 12]>::try_from(fields).expect("Expected 12 reference fields");
        let key = [
            phase, state, worker, approved, caller, action, target, now, deadline,
        ];
        assert!(inputs.insert(key), "Duplicate reference input {key:?}");
        let assignment = match state {
            "missing" => None,
            _ => Some(MetadataAssignment {
                worker,
                recipient: worker,
                resource: approved,
                deadline: deadline.parse().unwrap(),
                state: match state {
                    "active" => State::Active,
                    "cancelled" => State::Cancelled,
                    "completed" => State::Completed,
                    "expired" => State::Expired,
                    _ => panic!("Unexpected state {state}"),
                },
            }),
        };
        let input = Input {
            phase: match phase {
                "invoke" => Phase::Invoke,
                "release" => Phase::Release,
                _ => panic!("Unexpected phase {phase}"),
            },
            verified_worker: caller,
            action,
            resource: target,
            now: now.parse().unwrap(),
            assignment,
        };
        assert_eq!(
            evaluate(input),
            expected(decision, reason, transition),
            "Case {line:?}"
        );
    }
    assert_eq!(inputs.len(), 1344, "Incomplete reference matrix");
}
