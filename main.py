import argparse
import os
import subprocess
import sys


def interactive_menu():
    print("=" * 68)
    print("  AKADEMIK OFIS - CIFT AKISLI YONETICI (v4.0)")
    print("  1) Yeni 13 Modullu Evrensel Sistem (Denetim -> Analiz -> 13 Modul)")
    print("  2) Mevcut Cok Turlu Hakemli Sistem (v3.1 / academic_workstation)")
    print("=" * 68)
    choice = input("Hangi akisi calistirmak istiyorsunuz? [1 / 2]: ").strip()

    if choice == "1":
        project = input("Proje adi [orn: gol_calismasi]: ").strip() or "gol_calismasi"
        excel_path = (
            input("Excel yolu (data_input/ veya 00_Girdi/) [data_input/gol_veri.xlsx.xlsx]: ").strip()
            or "data_input/gol_veri.xlsx.xlsx"
        )
        journal = (
            input("Hedef SCIE dergi [Computers and Electronics in Agriculture]: ").strip()
            or "Computers and Electronics in Agriculture"
        )
        language = input("Makale dili [English / Turkish] [English]: ").strip() or "English"
        section_mode = (
            input("Results & Discussion yapisi [combined / separate] [combined]: ").strip()
            or "combined"
        )
        start_mod = input("Baslangic modulu (1-13) [1]: ").strip() or "1"
        end_mod = input("Bitis modulu (1-13) [13]: ").strip() or "13"

        cmd = [
            sys.executable,
            "main_orchestrator.py",
            "--project",
            project,
            "--excel",
            excel_path,
            "--journal",
            journal,
            "--language",
            language,
            "--section_mode",
            section_mode,
            "--start_module",
            start_mod,
            "--end_module",
            end_mod,
        ]
        subprocess.run(cmd, check=True)

    elif choice == "2":
        input_file = (
            input("Girdi dosyasi [data_input/gol_veri.xlsx.xlsx]: ").strip()
            or "data_input/gol_veri.xlsx.xlsx"
        )
        rounds = input("Hakem tur sayisi [10]: ").strip() or "10"
        language = input("Dil [English / Turkish] [English]: ").strip() or "English"
        journal_tier = (
            input("Dergi hedefi [SCIE_Subscription_Q1_Q4]: ").strip()
            or "SCIE_Subscription_Q1_Q4"
        )

        if os.path.exists("main_orchestrator_v3_1.py"):
            cmd = [
                sys.executable,
                "main_orchestrator_v3_1.py",
                "--input",
                input_file,
                "--rounds",
                rounds,
                "--lang",
                language,
                "--tier",
                journal_tier,
            ]
            subprocess.run(cmd, check=True)
        else:
            print("[UYARI] main_orchestrator_v3_1.py bulunamadi. Mevcut depodaki v3.1 orkestrator dosyasini buraya yerlestirin.")
            print(f"Secilen parametreler -> Dosya: {input_file}, Tur: {rounds}, Dil: {language}, Hedef: {journal_tier}")
    else:
        print("Gecersiz secim. Lutfen 1 veya 2 giriniz.")


def main():
    parser = argparse.ArgumentParser(description="Akademik Ofis Cift Akisli Giris Noktasi")
    parser.add_argument("--flow", choices=["menu", "13mod", "v3_1"], default="menu", help="Calistirilacak akis")
    parser.add_argument("--project", default="gol_calismasi")
    parser.add_argument("--excel", default="data_input/gol_veri.xlsx.xlsx")
    parser.add_argument("--journal", default="Computers and Electronics in Agriculture")
    parser.add_argument("--language", default="English")
    parser.add_argument("--section_mode", default="combined")
    parser.add_argument("--start_module", type=int, default=1)
    parser.add_argument("--end_module", type=int, default=13)
    parser.add_argument("--rounds", type=int, default=10)
    parser.add_argument("--tier", default="SCIE_Subscription_Q1_Q4")
    args, unknown = parser.parse_known_args()

    if args.flow == "menu" and not unknown and len(sys.argv) == 1:
        interactive_menu()
    elif args.flow == "13mod":
        cmd = [
            sys.executable,
            "main_orchestrator.py",
            "--project",
            args.project,
            "--excel",
            args.excel,
            "--journal",
            args.journal,
            "--language",
            args.language,
            "--section_mode",
            args.section_mode,
            "--start_module",
            str(args.start_module),
            "--end_module",
            str(args.end_module),
        ]
        subprocess.run(cmd, check=True)
    elif args.flow == "v3_1":
        if os.path.exists("main_orchestrator_v3_1.py"):
            cmd = [
                sys.executable,
                "main_orchestrator_v3_1.py",
                "--input",
                args.excel,
                "--rounds",
                str(args.rounds),
                "--lang",
                args.language,
                "--tier",
                args.tier,
            ]
            subprocess.run(cmd, check=True)
        else:
            print("[BILGI] v3.1 akisi secildi; depo kokundeki v3.1 orkestrator betigini baglayin.")
    else:
        interactive_menu()


if __name__ == "__main__":
    main()
