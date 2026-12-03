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


def balmain_impedance(omega, length, radius, omega_p, omega_c, nu):
    omega = np.asarray(omega, dtype=complex)

    eps1 = epsilon_1(omega, omega_p, omega_c, nu)
    eps3 = epsilon_3(omega, omega_p, nu)

    z = ((-1j) / (2 * np.pi * omega * EPS0 * eps1 * length)) * (
        np.log(length / radius) - 1 + np.sqrt(np.log(eps1 / eps3))
    )

    return z