"""Extension points for non-MVP supplier sources.

PDF extraction and supplier portal automation are deliberately not enabled in this MVP.
Implement and test a supplier-specific adapter before advertising either source as supported.
Portal automation must comply with the supplier's terms and applicable access policies.
"""
class NotImplementedSource(RuntimeError):
    pass

class PdfSupplierAdapter:
    def parse(self, content: bytes):
        raise NotImplementedSource("PDF ingestion is not implemented; use CSV or XLSX.")

class SupplierPortalAdapter:
    def fetch(self, supplier_config: dict):
        raise NotImplementedSource("Portal automation is not implemented; configure a permitted supplier-specific adapter.")
