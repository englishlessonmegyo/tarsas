# 🎄 Karácsonyi Kígyós-Létrás (Online Csapatjáték)

Online, valós idejű Kígyós-Létrás angol-karácsonyi társasjáték 13 éves diákoknak (B1 szintű, *Fun Fact* és találós kérdésekkel), **3 fős csapatokkal**, **tanári vezérlővel**, **fókuszfigyelővel**, **karácsonyi hangeffektekkel** és **kivetítő nézettel**.

## 🌐 Elérés weboldalon (Render.com — 2 kattintás, ingyenes)
1. Kattints ide a szerver elindításához ezen a repón:
   **[🚀 Deploy to Render](https://render.com/deploy?repo=https://github.com/englishlessonmegyo/tarsas)**
2. A Render a repóban lévő `render.yaml` alapján automatikusan elindítja a szervert, és kapsz egy állandó `https://...onrender.com` webcímet:
   - **Diákoknak (telefonra):** `https://<sajat-render-cim>/` (szobakód: `XMAS`)
   - **Kivetítőre / táblára:** `https://<sajat-render-cim>/kivetito`
   - **Tanári oldal:** `https://<sajat-render-cim>/tanar` (a beállított tanári jelszóval)

## 🎅 Windows alkalmazás (`.exe`)
Töltsd le közvetlenül a Mikulás ikonos, önálló Windows alkalmazást (Python nem szükséges hozzá):
- **[⬇️ KaracsonyiKigyosLetras.exe letöltése](https://github.com/englishlessonmegyo/tarsas/raw/main/KaracsonyiKigyosLetras.exe)**

Indítás után az alkalmazásban van a **Szerver indítása / leállítása** gomb, külön kiírja a **Diák** és **Kivetítő** linket, és magában az ablakban mutatja a **Tanári oldalt**.

## 🍎 Mac / helyi indítás
```bash
./inditas.command
```
Elindítja a szervert és egy ingyenes `trycloudflare.com` publikus HTTPS linket is ad más hálózatról csatlakozó diákoknak.

## ✨ Főbb funkciók
- **Automatikus 3 fős angol csapatok:** egyedi bábuval, lépésenkénti animációval, dobás–lépés szünettel és karácsonyi hangeffektekkel.
- **160 db ismétlésmentes, kiegyensúlyozott B1 angol kérdés:** sűrű `🎁` kártyamezőkkel; hibás válasz esetén **3 mező visszalépés** (és ha kígyófejre ér, lecsúszik); 3 másodperces automatikus bezárás a telefonon.
- **Többcsapatos befejezés:** a kör addig tart, amíg már csak 1 csapat marad a pályán.
- **Tanári oldal (`/tanar`):** teljes kérdésbank, csapatkezelés, fókusz-figyelő (másik fül/app észlelése, 10 jelzés után zárolás, telefonbarát módban).
