use super::Node;

const N: usize = Node::COUNT;

/// Nodal conductance equations for one solver pass.
#[derive(Clone, Debug)]
pub struct Net {
    g: [[f64; N]; N],
    rhs: [f64; N],
}

impl Default for Net {
    fn default() -> Self {
        let mut g = [[0.0; N]; N];
        for (i, row) in g.iter_mut().enumerate() {
            row[i] = 1e-6;
        }
        Self { g, rhs: [0.0; N] }
    }
}

impl Net {
    /// Every node tied to ground by a tiny conductance.
    pub fn new() -> Self {
        Self::default()
    }

    /// Conductance from `a` to ground.
    pub fn shunt(&mut self, a: Node, s: f64) {
        let a = a as usize;
        self.g[a][a] += s;
    }

    /// Current into `a`.
    pub fn inject(&mut self, a: Node, amps: f64) {
        self.rhs[a as usize] += amps;
    }

    /// Conductance between `a` and `b`.
    pub fn tie(&mut self, a: Node, b: Node, s: f64) {
        let (a, b) = (a as usize, b as usize);
        self.g[a][a] += s;
        self.g[b][b] += s;
        self.g[a][b] -= s;
        self.g[b][a] -= s;
    }

    /// A voltage source behind a resistance.
    pub fn source(&mut self, a: Node, volts: f64, ohms: f64) {
        self.shunt(a, 1.0 / ohms);
        self.inject(a, volts / ohms);
    }

    /// `a` to `b` through a fixed drop: a conducting diode.
    pub fn drop(&mut self, a: Node, b: Node, volts: f64, ohms: f64) {
        self.tie(a, b, 1.0 / ohms);
        self.inject(a, volts / ohms);
        self.inject(b, -volts / ohms);
    }

    /// Node voltages by Gaussian elimination with partial pivoting. The
    /// equations are consumed.
    #[allow(clippy::needless_range_loop)]
    pub fn solve(&mut self, v: &mut [f64; N]) {
        for c in 0..N {
            let mut p = c;
            for r in c + 1..N {
                if self.g[r][c].abs() > self.g[p][c].abs() {
                    p = r;
                }
            }
            if p != c {
                self.g.swap(c, p);
                self.rhs.swap(c, p);
            }
            for r in c + 1..N {
                let f = self.g[r][c] / self.g[c][c];
                if f == 0.0 {
                    continue;
                }
                for k in c..N {
                    self.g[r][k] -= f * self.g[c][k];
                }
                self.rhs[r] -= f * self.rhs[c];
            }
        }
        for r in (0..N).rev() {
            let mut sum = self.rhs[r];
            for k in r + 1..N {
                sum -= self.g[r][k] * v[k];
            }
            v[r] = sum / self.g[r][r];
        }
    }
}
