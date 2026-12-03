"""
Balmain (1964) short-dipole input impedance in a cold magnetoplasma,
scaled-dimension form (thesis eqs. 1.47-1.50):

    Z_in = 1 / (j w pi eps0 L') * (ln(L'/R') - 1)                      (1.47)
    L'   = L * sqrt(eps1) * sqrt(T)                                     (1.48)
    R'   = (R/2) * ( eps1*sqrt(eps3)/sqrt(T) + sqrt(eps1)*sqrt(eps3) )  (1.49)
    T    = eps1 * sin(theta)^2 + eps3 * cos(theta)^2                    (1.50)

Conventions
-----------
- e^{+j w t} time dependence (unchanged from the original file).
- `length` is the FULL tip-to-tip dipole length; the thesis formula uses
  the half-length L = length/2 and the pi in (1.47), which reproduces
  the old code's 2*pi*length prefactor in the vacuum limit.
- The "eps0" in (1.50) of the write-up is the TRANSVERSE tensor element
  (Balmain's K0), not free-space permittivity: with literal eps0 the
  expression is dimensionally inconsistent and collapses L'.
- theta_deg is the angle between the dipole axis and the DC magnetic
  field. Default 90 deg (dipole perpendicular to B, matching the FDTD
  deck). Irrelevant when omega_c = 0.
- The square roots are taken PER TENSOR ELEMENT (principal branch,
  Re >= 0). Do NOT fold them into single roots of the products eps1*T or
  eps1*eps3: below the plasma frequency Re(eps) < 0, the single-root
  reading flips the sign of L' and makes the two terms of (1.49) cancel
  (R' -> 0, division by zero at some frequencies). With nu > 0 the
  principal branch is the physically correct passive one, and the
  lossless hyperbolic case is recovered as nu -> 0+.
- This form omits the gyrotropic eps2 term that enters some special
  orientations in Balmain's full paper; it is the standard form used in
  the plasma-antenna literature and the thesis.

Run `python balmain.py` to execute the self-tests.
"""

import numpy as np

# Vacuum permittivity (SI), matching EPSILON_0 in src/utils/constants.h
EPS0 = 8.85418781762039e-12


def epsilon_1(omega, omega_p, omega_c, nu):
    """
    Generates epsilon_1 of the permittivity tensor
    :param omega: angular frequency [rad/s] (scalar or array)
    :param omega_p: electron plasma angular frequency [rad/s]
    :param omega_c: electron cyclotron angular frequency [rad/s]
    :param nu: electron-neutral collision frequency [rad/s]
    :return: epsilon_1 (scalar or array)
    """
    u = 1 - 1j * (nu / omega)
    return 1 - (omega_p**2 * u) / ((omega**2 * u**2) - omega_c**2)


def epsilon_3(omega, omega_p, nu):
    """
    Generates epsilon_3 of the permittivity tensor
    :param omega: angular frequency [rad/s] (scalar or array)
    :param omega_p: electron plasma angular frequency [rad/s]
    :param nu: electron-neutral collision frequency [rad/s]
    :return: epsilon_3 (scalar or array)
    """
    u = 1 - 1j * (nu / omega)
    return 1 - (omega_p**2) / (omega**2 * u)


def balmain_impedance(omega, length, radius, omega_p, omega_c, nu,
                      theta_deg=90.0):
    """
    Balmain short-dipole input impedance, anisotropic form (eqs. 1.47-1.50).
    :param omega: angular frequency [rad/s] (scalar or array)
    :param length: FULL tip-to-tip dipole length [m]; the model uses the
                   half-length L = length/2 internally
    :param radius: wire radius [m]
    :param omega_p: electron plasma angular frequency [rad/s]
    :param omega_c: electron cyclotron angular frequency [rad/s]
    :param nu: electron-neutral collision frequency [rad/s]; keep nu > 0
                (branch selection below fp is ambiguous for nu = 0)
    :param theta_deg: angle between dipole axis and B0 [deg], default 90
    :return: input impedance [ohm] (scalar or array, complex)
    """
    omega = np.asarray(omega, dtype=complex)

    eps1 = epsilon_1(omega, omega_p, omega_c, nu)
    eps3 = epsilon_3(omega, omega_p, nu)

    th = np.deg2rad(theta_deg)
    T = eps1 * np.sin(th) ** 2 + eps3 * np.cos(th) ** 2      # (1.50)

    # Per-element principal square roots (see module docstring)
    s1 = np.sqrt(eps1)
    s3 = np.sqrt(eps3)
    sT = np.sqrt(T)

    L = 0.5 * length                                        # half-length
    Lp = L * s1 * sT                                        # (1.48)
    Rp = 0.5 * radius * (eps1 * s3 / sT + s1 * s3)          # (1.49)

    z = (1 / (1j * np.pi * omega * EPS0 * Lp)) * (np.log(Lp / Rp) - 1)

    return z


if __name__ == "__main__":
    # Self-tests (all must pass)
    L, R = 0.505, 1.4e-3                     # 1.01 m dipole
    f = np.logspace(6, 8.3, 600)             # 1 MHz .. ~200 MHz
    w = 2 * np.pi * f
    ok = True

    # 1) Vacuum limit -> Z = (ln(L/R) - 1) / (j w pi eps0 L)
    Z = balmain_impedance(w, 2 * L, R, 0.0, 0.0, 0.0)
    Zref = (np.log(L / R) - 1.0) / (1j * w * np.pi * EPS0 * L)
    err = np.max(np.abs(Z - Zref)) / np.max(np.abs(Zref))
    print(f"vacuum limit         : rel. err = {err:.2e}")
    ok &= err < 1e-10

    # 2) Unmagnetized limit -> Z = (ln(L/R) - 1) / (j w pi eps0 eps L),
    #    must hold below fp as well (Re(eps) < 0 band)
    wp, nu = 2 * np.pi * 8.86e6, 2 * np.pi * 0.2 * 8.86e6
    eps = epsilon_3(w, wp, nu)
    Z = balmain_impedance(w, 2 * L, R, wp, 0.0, nu)
    Zref = (np.log(L / R) - 1.0) / (1j * w * np.pi * EPS0 * eps * L)
    err = np.max(np.abs(Z - Zref)) / np.max(np.abs(Zref))
    print(f"unmagnetized limit   : rel. err = {err:.2e} (incl. Re(eps)<0)")
    ok &= err < 1e-10

    # 3) Orientation matters when B != 0, not when B = 0
    wc = 2 * np.pi * 5.18e6
    Zp = balmain_impedance(w, 2 * L, R, wp, wc, nu, theta_deg=0.0)
    Zq = balmain_impedance(w, 2 * L, R, wp, wc, nu, theta_deg=90.0)
    diff = np.max(np.abs(Zp - Zq)) / np.max(np.abs(Zq))
    Zp0 = balmain_impedance(w, 2 * L, R, wp, 0.0, nu, theta_deg=0.0)
    Zq0 = balmain_impedance(w, 2 * L, R, wp, 0.0, nu, theta_deg=90.0)
    diff0 = np.max(np.abs(Zp0 - Zq0)) / np.max(np.abs(Zq0))
    print(f"theta=0 vs 90 (fc>0) : rel. diff = {diff:.2e} (must be > 0)")
    print(f"theta=0 vs 90 (fc=0) : rel. diff = {diff0:.2e} (must be ~0)")
    ok &= diff > 1e-3 and diff0 < 1e-10

    # 4) Sanity: peak |Z| below 30 MHz for the current comparison run
    m = f <= 30e6
    i = np.argmax(np.abs(Zq0[m]))
    print(f"peak |Z| < 30 MHz (fp=8.86MHz, nu=0.2fp, L=1.01m, r=1.4e-3m):"
          f" {np.abs(Zq0[m])[i]:.3e} ohm at {f[m][i]/1e6:.2f} MHz")

    print("ALL SELF-TESTS PASSED" if ok else "SELF-TEST FAILURE")
    