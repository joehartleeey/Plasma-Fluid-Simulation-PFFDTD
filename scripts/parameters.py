

import numpy as np
from scipy.constants import e, epsilon_0, electron_mass

import matplotlib
matplotlib.use("pgf") 

import matplotlib.pyplot as plt

plt.rcParams.update({
    "pgf.texsystem": "pdflatex",
    "text.usetex": False,
    "font.family": "sans-serif",
    "mathtext.fontset": "dejavusans",   # matplotlib's closest sans-serif math
    "pgf.preamble": "\n".join([
        r"\usepackage[scaled]{helvet}",
        r"\renewcommand{\familydefault}{\sfdefault}",
    ]),
})
    # "font.family": "sans-serif",
    # "font.sans-serif": ["Helvetica"],
    # "text.latex.preamble": r"\usepackage{helvet}"

decades = np.arange(9, 12)            # exponents 9, 10, 11
ne = np.concatenate([
    10.0**decades * 1.0,              # 1e9, 1e10, 1e11
    10.0**decades * 3.0,              # 3e9, 3e10, 3e11
    [5e11, 1e12, 1.5e12, 2e12, 3e12], # refinements + F2 peak
])
ne = np.sort(ne)


print(ne)


B = np.array([34461.47576731483e-9]) # T
V_ratio = 0.1 # [dimensionless]
elevation = 90 # degrees
azimuth = 0 # degrees

const = np.sqrt((e**2)/(epsilon_0*electron_mass)) / (2*np.pi)

w_p = np.sqrt((ne*e**2)/(epsilon_0*electron_mass))
w_c = (abs(e)*B)/(electron_mass)

f_p = w_p / (2*np.pi)
f_c = w_c / (2*np.pi)

print(f_p)
print(f_c)

# with open("output.txt", "w") as file:
#         file.writelines()


x = np.arange(1, 12) 

fig, ax1 = plt.subplots(figsize=(7, 4.5))

# Left axis: electron density
ax1.semilogy(x, ne, 'o-', color='tab:blue', label=r'$n_e$')
ax1.set_xlabel('Case index')
ax1.set_ylabel(r'$n_e$ (m$^{-3}$)')
ax1.tick_params(axis='y')
ax1.set_ylim(5e8, 1e13)

# Right axis: plasma frequency
ax2 = ax1.twinx()
ax2.semilogy(x, f_p/1e6, 's--', color='tab:red', label=r'$f_p$')
ax2.set_ylabel(r'$f_p$ (MHz)')
ax2.tick_params(axis='y')
ax2.set_ylim(0.1, 100)

lines1, labels1 = ax1.get_legend_handles_labels()
lines2, labels2 = ax2.get_legend_handles_labels()
ax1.legend(lines1 + lines2, labels1 + labels2, loc='upper left')

plt.title("Sweep parameters: plasma densities and associated frequency")


# plt.tight_layout()
plt.show()
plt.savefig("results/fig_density_grid.pgf")

# np.savetxt("results/f_p_values.txt", f_p, fmt='"%.10e"')
np.savetxt("results/f_c_values.txt", f_c, fmt='"%.10e"')

