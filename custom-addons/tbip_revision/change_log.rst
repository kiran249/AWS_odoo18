18.0.0.0.1 (18-June-2026) **TB-210050
------------------------------------------------------------
Initial release of the configurable revision feature dynamically by selecting the model in revision config model(tbip_revision).

18.0.0.0.2 (15-July-2026) **TB-260003
------------------------------------------------------------
Gated the Create Revision button on a revision_allowed flag when the target model provides it.

18.0.0.0.3 (30-July-2026) **TB-210050
------------------------------------------------------------
bug fix related to revision_allowed field undefined error

18.0.0.0.4 (20-Oct-2026) **TB-210050
------------------------------------------------------------
Removed revision button visibility code 

18.0.0.0.5 (25-Nov-2026) **TB-210050
------------------------------------------------------------
Fixed upgrade-time ParseError on models whose primary form has no button_box.