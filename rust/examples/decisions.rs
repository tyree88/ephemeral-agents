//! Native leg of the M4 experiment. stdin is the shared synthetic schedule.
//! Parse and check the workload outside each timed decision.
use ephemeral_authorization::{
    evaluate, Decision, Denial, Input, MetadataAssignment, Phase, State, Transition,
};
use std::hint::black_box;
use std::io::{self, Read};
use std::sync::Barrier;
use std::thread;
use std::time::Instant;

fn case(kind: u8) -> (Input<'static>, Decision) {
    let denied = |reason| Decision::Deny {
        reason,
        transition: None,
    };
    let expected = match kind {
        b'0' => Decision::Allow,
        b'1' => denied(Denial::OutsideAssignment),
        b'2' => Decision::Deny {
            reason: Denial::Expired,
            transition: Some(Transition::Expire),
        },
        b'3' | b'4' => denied(Denial::Cancelled),
        _ => panic!("unknown scenario"),
    };
    let input = Input {
        phase: if kind == b'4' {
            Phase::Release
        } else {
            Phase::Invoke
        },
        verified_worker: "worker",
        action: "metadata.read",
        resource: if kind == b'1' { "beta" } else { "alpha" },
        now: 1.0,
        assignment: Some(MetadataAssignment {
            worker: "worker",
            recipient: "worker",
            resource: "alpha",
            state: if kind >= b'3' {
                State::Cancelled
            } else {
                State::Active
            },
            deadline: if kind == b'2' { 1.0 } else { 300.0 },
        }),
    };
    (input, expected)
}

fn checked_case(kind: u8, definition: &str) -> (Input<'static>, Decision) {
    let (input, expected) = case(kind);
    let grant = input.assignment.unwrap();
    let facts = format!(
        "{:?} {} {} {} {:?} {} {} {} {:?} {:?}",
        input.phase,
        input.verified_worker,
        input.action,
        input.resource,
        input.now,
        grant.worker,
        grant.recipient,
        grant.resource,
        grant.state,
        grant.deadline
    );
    assert_eq!(facts, definition);
    (input, expected)
}

fn run(schedule: &str, lanes: usize, cases: &[(Input<'_>, Decision)]) {
    let work: Vec<_> = schedule
        .bytes()
        .map(|k| cases[usize::from(k - b'0')])
        .collect();
    let ready = &Barrier::new(lanes + 1);
    let start = &Barrier::new(lanes + 1);
    thread::scope(|scope| {
        let handles: Vec<_> = work
            .chunks_exact(work.len() / lanes)
            .map(|chunk| {
                scope.spawn(move || {
                    let mut results = Vec::with_capacity(chunk.len());
                    ready.wait();
                    start.wait();
                    for &(input, _) in chunk {
                        let before = Instant::now();
                        let answer = black_box(evaluate(black_box(input)));
                        results.push((before.elapsed().as_nanos(), answer));
                    }
                    (Instant::now(), results)
                })
            })
            .collect();
        ready.wait();
        let before = Instant::now();
        start.wait();
        let runs: Vec<_> = handles.into_iter().map(|h| h.join().unwrap()).collect();
        let last = runs.iter().map(|r| r.0).max().unwrap();
        print!("{}", (last - before).as_nanos());
        for ((ns, answer), (_, expected)) in runs.into_iter().flat_map(|r| r.1).zip(&work) {
            assert_eq!(answer, *expected);
            print!(" {ns}");
        }
        println!();
    });
}

fn main() {
    let lanes: usize = std::env::args().nth(1).unwrap().parse().unwrap();
    let mut input = String::new();
    io::stdin().read_to_string(&mut input).unwrap();
    let mut lines = input.lines();
    let cases: Vec<_> = (b'0'..=b'4')
        .map(|k| checked_case(k, lines.next().unwrap()))
        .collect();
    for schedule in lines {
        assert!(lanes > 0 && !schedule.is_empty() && schedule.len() % lanes == 0);
        run(schedule, lanes, &cases);
    }
}
