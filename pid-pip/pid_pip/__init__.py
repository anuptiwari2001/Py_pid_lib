"""pid-pip: PIP PIC001 (US process industry) P&ID parsing."""
from .pip_isa_wrapper import (LineWeightClass, LineWeightThresholds, OffPageConnector, PIPISAWrapper,
                              PIPLegend, classify_line_weight, detect_legend, detect_off_page_connectors)
from .pip_line_parser import (DEFAULT_INSULATION_CODES, DEFAULT_SERVICE_CODES, PIPLineTag,
                              PIPLineTagError, is_pip_line_tag, parse_pip_line_tag)
from .pip_parser import PIPParser
from .pip_symbol_recognizer import recognize_clusters, recognize_pip_symbol

__version__ = "0.1.0"
