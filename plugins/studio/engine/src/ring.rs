// A single-producer, single-consumer ring of samples (#5318): the input's thread pushes what it captures without ever
// waiting or allocating, and the take's writer pops it onto the disk at its own pace. A disk that stalls fills the ring
// rather than holding up the input, which would lose samples at the sound card; a ring that fills drops what doesn't fit
// and counts it.
use std::cell::UnsafeCell;
use std::sync::atomic::{AtomicUsize, Ordering};

pub struct Ring {
    buf: Box<[UnsafeCell<f32>]>,
    /// Counts of samples pushed and popped since the start: their difference is what waits
    head: AtomicUsize,
    tail: AtomicUsize,
}

// One thread pushes and one pops: a slot is written only while it is free (before head moves past it) and read only
// while it is full (before tail moves past it), which the acquire and release pairs below order
unsafe impl Sync for Ring {}

impl Ring {
    pub fn new(capacity: usize) -> Self {
        let buf = (0..capacity.max(1)).map(|_| UnsafeCell::new(0.0)).collect();
        Ring { buf, head: AtomicUsize::new(0), tail: AtomicUsize::new(0) }
    }

    /// The producer's: as many of `data` as there is room for, in whole units (a frame's samples), so the file never
    /// gets half a frame. How many went in.
    pub fn push(&self, data: &[f32], unit: usize) -> usize {
        let head = self.head.load(Ordering::Relaxed);
        let tail = self.tail.load(Ordering::Acquire);
        let free = self.buf.len() - (head - tail);
        let unit = unit.max(1);
        let n = data.len().min(free - free % unit);
        for (k, v) in data[..n].iter().enumerate() {
            // SAFETY: slots head..head+n are free: the consumer has read them (tail is past them) and won't again
            // until head moves
            unsafe { *self.buf[(head + k) % self.buf.len()].get() = *v };
        }
        self.head.store(head + n, Ordering::Release);
        n
    }

    /// The consumer's: up to out.len() samples, how many
    pub fn pop(&self, out: &mut [f32]) -> usize {
        let tail = self.tail.load(Ordering::Relaxed);
        let head = self.head.load(Ordering::Acquire);
        let n = out.len().min(head - tail);
        for (k, o) in out[..n].iter_mut().enumerate() {
            // SAFETY: slots tail..tail+n are full: the producer wrote them before its release of head
            *o = unsafe { *self.buf[(tail + k) % self.buf.len()].get() };
        }
        self.tail.store(tail + n, Ordering::Release);
        n
    }

    pub fn waiting(&self) -> usize {
        self.head.load(Ordering::Acquire) - self.tail.load(Ordering::Acquire)
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::sync::Arc;

    #[test]
    fn what_goes_in_comes_out_in_order_across_threads() {
        let ring = Arc::new(Ring::new(1000));
        let r = ring.clone();
        let total = 200_000;
        let producer = std::thread::spawn(move || {
            let mut next = 0;
            while next < total {
                let block: Vec<f32> = (next..(next + 64).min(total)).map(|v| v as f32).collect();
                let n = r.push(&block, 1);
                next += n;
                if n < block.len() {
                    std::thread::yield_now();
                }
            }
        });
        let mut got = Vec::with_capacity(total);
        let mut buf = [0f32; 300];
        while got.len() < total {
            let n = ring.pop(&mut buf);
            got.extend_from_slice(&buf[..n]);
        }
        producer.join().unwrap();
        assert!(got.iter().enumerate().all(|(i, v)| *v == i as f32));
    }

    #[test]
    fn a_full_ring_takes_what_fits() {
        let ring = Ring::new(10);
        assert_eq!(ring.push(&[1.0; 8], 2), 8);
        assert_eq!(ring.push(&[2.0; 8], 2), 2);
        assert_eq!(ring.waiting(), 10);
        let mut out = [0f32; 3];
        assert_eq!(ring.pop(&mut out), 3);
        // Three free, a stereo frame's two of them taken: never half a frame
        assert_eq!(ring.push(&[3.0; 8], 2), 2);
    }
}
