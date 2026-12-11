**Goal Seek**: select the formula cell, open *Data > What-If Analysis > Goal Seek…*,
enter the target value and the input cell, click *Solve*, then *Accept* or *Discard*.

**Scenario Manager**: *Add scenario*, choose the changing cells (up to 32), click
*Load cells*, edit the values and *Save*. *Show* writes a scenario's values into the
sheet (undo with Ctrl+Z). Pick result cells and click *Create summary sheet* for a
comparison report.

**Data Table**: lay the table out as in Excel, select it, open *Data Table…*, give the
row and/or column input cell and click *Compute table*.

* Column input only: formulas in the first row (from the 2nd column), input values
  down the first column.
* Row input only: formulas in the first column (from the 2nd row), input values across
  the first row.
* Both: one formula in the top-left cell, row values across the first row, column
  values down the first column.

Notes:

* Calculations run on a private copy of the workbook, so other users never see trial
  values and the result is written back as a single undoable change.
* ODOO.* / PIVOT formulas are treated as constants (their current values) during the
  analysis, because they are server lookups.
* Data Table and Scenario Summary results are values, not live formulas (unlike Excel's
  `{=TABLE()}`). Run them again after changing the model.
* What-If menus are hidden in read-only spreadsheets.
