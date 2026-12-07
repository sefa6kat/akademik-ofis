import os
import docx
from src.config import PipelineConfig
from src.core.llm_client import UniversalLLMClient
from src.core.docx_utils import create_clean_docx

def run_module_08(cfg: PipelineConfig, llm: UniversalLLMClient):
    out_dir = cfg.module_dir(8)
    audit_doc = docx.Document(os.path.join(cfg.module_dir(1), "Modul_01_Denetim_Raporu.docx"))
    audit_text = "\n".join([p.text for p in audit_doc.paragraphs])

    lim_text = llm.generate_text(
        f"Dil: {cfg.language}. Veri denetim raporundaki kisitlari ve yontemsel sinirlari durustce isleyen 'Limitations' ve sonraki calismalar icin somut yol haritasi sunan 'Future Research' alt basliklarini yaz.",
        f"Denetim Raporu:\n{audit_text[:10000]}"
    )
    create_clean_docx("Limitations and Future Research", lim_text.split("\n\n"),
                      os.path.join(out_dir, "Modul_08_Limitations_Future.docx"))
    print("[OK] Modul 08 tamamlandi.")
