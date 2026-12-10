# أوامر التوليد (Prompts)

الأوامر مكتوبة بالإنجليزية لأن نماذج التوليد تفهمها بدقة أعلى، والعناوين بالعربية.

**طريقة الاستخدام:** أرفق مع كل أمر صورة المرجع المذكورة **فقط**. لا تُرفق الصورة الجماعية لتحديد وجه أي شخصية.

---

## 0. الأسلوب الموحد (يُلحق بكل أمر)
```
STYLE: cinematic semi-realistic 3D animation, feature-film quality, faithful facial likeness to the reference photo,
subtle painterly texture, warm golden practical lighting from brass lanterns and chandeliers, soft volumetric light
with floating dust, shallow depth of field, anamorphic 2.39 look framed in 16:9, rich realistic fabric folds and
embroidery, dignified calm acting, no cartoon proportions, no exaggerated expressions, no text, no watermark, no logos.
```

**أمر سلبي** (للنماذج التي تدعمه):
```
cartoon, chibi, doll-like skin, plastic look, distorted face, different person, extra fingers, text, watermark, logo,
modern objects, phones, crowd in background
```

---

## 1. لوحات الشخصيات (Character Sheets)

الهدف من كل لوحة: الوجه من الأمام + الوجه بزاوية ثلاثة أرباع + كامل الجسم بالملابس المعتمدة، على خلفية محايدة.

### الشيخ إبراهيم انياس — المرجع: `assets/references/ibrahim_niass.webp`
```
Character sheet of the elderly man in the reference photo, exact same face: dark skin, full round face with prominent
cheeks, round eyeglasses with a defined upper frame, short mostly-white beard and thin moustache, warm broad smile.
Wearing a large voluminous white turban and a flowing white Mauritanian daraa (boubou) with subtle tone-on-tone
brocade. Front view, three-quarter view, full body seated cross-legged on a cushion. Neutral warm-grey background.
[STYLE]
```
ملاحظة: المرجع صورة قديمة بلا ألوان. لون البشرة الداكن والملابس البيضاء مأخوذة من الصورة الجماعية المعتمدة.

### الشيخ محمدو النحوي — المرجع: `assets/references/mohamedou_nahwi.webp`
```
Character sheet of the elderly man in the reference photo, exact same face: wheat-toned skin with scattered dark
freckles and age spots on forehead and cheeks, deep wrinkles and nasolabial folds, dark oval prescription glasses,
full thick white beard of medium length, white moustache, grave dignified expression. Wearing a white turban and white
Mauritanian garments. Front view, three-quarter view, full body seated cross-legged on a cushion. Neutral background.
[STYLE]
```

### الشيخ محمد الحافظ النحوي — المرجع: `assets/references/mohamed_hafiz_nahwi.webp`
```
Character sheet of the man in the reference photo, exact same face: light wheat-toned skin, NO glasses, short neatly
trimmed white beard, thin white moustache, smile lines around the eyes, gentle warm smile. Wearing a white turban and a
bright blue Mauritanian daraa with a golden embroidered edge. Front view, three-quarter view, full body seated
cross-legged on a cushion. Neutral background. Ignore the crowd and logo in the reference.
[STYLE]
```

### الشيخ الخليل النحوي — المرجع: `assets/references/khalil_nahwi.jpg`
```
Character sheet of the man in the reference photo, exact same face: tan wheat-toned skin, thin dark rectangular
eyeglasses, short neatly trimmed white beard framing the chin, white moustache, greyish eyebrows, calm serious
expression. Wearing a neat white turban and a pale-blue patterned silk Mauritanian daraa over a white collared shirt.
Front view, three-quarter view, full body seated cross-legged on a cushion. Neutral background. Ignore any text in the
reference. [STYLE]
```

### محمد المشري — المراجع: `assets/references/mushri_01_daraa.png` + `assets/references/mushri_02_suit.webp`
```
Character sheet of the man in the reference photos, exact same face: deep brown skin, full face, short neat black beard
connected to the moustache, thick black eyebrows, short curly black hair, thin metal-frame glasses, gentle respectful
smile. Wearing a red Mauritanian cap (taqiya) and a white embroidered daraa. Front view, three-quarter view, full body
standing upright with hands relaxed. Neutral background. [STYLE]
```
ملاحظة: المظهر (الطاقية الحمراء والنظارة والدراعة البيضاء) من الصورة الجماعية، والملامح الدقيقة من الصورتين الفرديتين.

---

## 2. المجلس الفارغ (Set)
```
Interior of a grand traditional Mauritanian majlis hall, empty. Central tall pointed arch glowing with warm golden light,
two side arches with carved wooden mashrabiya lattice, sand-colored plastered walls with geometric Islamic friezes,
hanging brass lanterns and a chandelier, long low leather and woven Mauritanian cushions along the back wall in two
groups with a central aisle, deep red Mauritanian carpets with diamond motifs, a lighter runner carpet down the centre
aisle. Wide establishing shot, eye level. [STYLE]
```

---

## 3. أوامر اللقطات

لكل لقطة: أولًا تُولَّد **صورة الإطار الأول** بالمراجع، ثم تُحوَّل إلى فيديو بأمر الحركة. التوقيت والوصف الكامل في `data/shots.json`.

| اللقطة | الإطار الأول (الصورة) | الحركة (فيديو) |
|---|---|---|
| S01 | Wide shot of the majlis; four sheikhs seated against the back wall in two pairs (screen-right to left: Ibrahim Niass, Mohamedou Nahwi, Mohamed al-Hafiz Nahwi, Khalil Nahwi); central aisle empty | slow dolly-in, fade from black, lantern flicker, dust in light |
| S02 | Medium shot on Ibrahim Niass and Mohamedou Nahwi seated | slow lateral truck from right to left past all four sheikhs, subtle breathing, small nods |
| S03 | Medium low-angle of Mohamed al-Mushri standing in the central aisle, central arch glowing behind him | slow push-in, he takes a calm breath and lifts his gaze toward the sheikhs |
| S04 | Close-up of Mohamed al-Mushri's face | slow push-in to tight close-up, respectful expression, slight smile, preparing to speak |
| S05 | Medium close-up of Mohamed al-Mushri reciting | static with very slow push; **lip-sync pass** with audio 0.00–3.40 s |
| S06 | Detail of the central arch ornament and descending golden light, **no people** | slow tilt up, light rays intensify |
| S07 | Close-up of Ibrahim Niass | gentle warm smile, slow nod, eyes toward the speaker |
| S08 | Close-up of Mohamed al-Mushri between verses | brief pause, breath |
| S09 | Close-up of Mohamedou Nahwi | dignified stillness, eyes close softly then open |
| S10 | Medium close-up of Mohamed al-Mushri | **lip-sync** with audio 20.70–22.40 s |
| S11 | Close-up of Mohamed al-Hafiz Nahwi | warm smile, slight head tilt |
| S12 | Medium close-up of Mohamed al-Mushri | **lip-sync** with audio 27.90–32.20 s |
| S13 | Close-up of Khalil Nahwi | serious face softens into a slight smile |
| S14 | Close-up of Mohamed al-Mushri | **lip-sync** with audio 35.90–42.57 s, then slow pull-back revealing all four sheikhs behind him |
| S15 | Wide frontal composition of all five | slow pull-out, light warms |
| S16–S17 | (لقطة S15 نفسها بعد التعتيم) | العنوان والعبارة يُضافان في المونتاج، لا بالتوليد |

ملاحظة: توقيتات الصوت أعلاه تقديرية من تحليل فترات الصمت. تُضبط نهائيًا بعد خطوة WhisperX.
