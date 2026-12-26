"""Example retaining-wall bid sets for Bidline's automatic takeoff. The installer puts them in 'Example plan sets'.

Run:  python make_example_plans.py [OUTDIR]   ->   for each project a drawing set and a separate geotechnical report (PDF), plus
example_plans_expected.json (the drawn wall values the reader test checks) and example_sets.json (every quantity the drawings
and reports show, for the takeoff answer key).

Each drawing set (ARCH-D, 11 to 15 sheets): G-001 cover and sheet index, G-002 general notes and design criteria, C-101 overall
wall plan with the borings, C-201... plan and profile of every wall (TW/BW at each profile point, footing, pad or pile schedules),
C-501 wall schedule and construction notes, S-301 to S-304 typical sections with their design tables, S-501 details, and, where
the project has pavers, L-101 hardscape plan and L-501 paver sections. Each report (letter size): summary of the design values,
field and laboratory work, design and construction recommendations, tables, boring location plan, subsurface profile, earth
pressure diagrams, grain size curves, boring logs and infiltration tests.

The drawings carry a real text layer, so a digital-PDF read needs no AI model. The walls are designed with the methods in the
estimating workbook (Rankine and Coulomb pressures, Das & Sivakugan stability checks, ACI flexure, cantilever soldier piles).
Every project, owner, consultant, boring and test result is fictional and invented for practice.

  1  Harborview Distribution Center, Kearny NJ (private)         5 walls: CIP, SRW, soldier pile at a railroad, Redi-Rock; pavers
  2  Route 23 / Parish Drive Interchange, Wayne NJ (federal-aid)  4 walls: 19 ft MSE, CIP with barrier, soldier pile on rock
  3  Lakeview Townhomes, Naperville IL (private)                  3 walls: Allan Block SRW and Redi-Rock on clay; pavers
  4  Riverside Transit Maintenance Base, Seattle WA (federal-aid)  4 walls: soldier pile at a mainline track, CIP, SRW; pavers

The drawing code is in example_sets/ (PyMuPDF only; the Liberation Sans fonts are used when installed, Helvetica otherwise).
"""
import os, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))

if __name__ == "__main__":
    outdir = sys.argv[1] if len(sys.argv) > 1 else HERE
    sys.exit(subprocess.call([sys.executable, os.path.join(HERE, "example_sets", "build.py"), outdir]))
