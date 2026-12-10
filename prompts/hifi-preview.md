# النسخة التجريبية عالية الدقة (High-Fidelity Preview)

**الهدف:** صورة ثابتة واحدة تبدو صورةً فوتوغرافية حقيقية، تجمع الشخصيات الخمس داخل المجلس. هي نفسها تكوين اللقطة **S15** المعتمد.

**ما يتغير:** هذا الملف يحل محل «الأسلوب الموحد (B)» في `generation-prompts.md`، ويستبدله بواقعية فوتوغرافية كاملة. أما التكوين وترتيب الجلوس وخريطة اللقطات فتبقى كما اعتُمدت.

---

## لماذا لا تُولَّد الصورة بأمر واحد
إذا طُلب من أي نموذج توليد وضع خمسة أشخاص حقيقيين في صورة واحدة دفعة واحدة، تظهر مشكلتان معروفتان:
1. **اختلاط الهويات:** تتشابه الوجوه، أو تنتقل ملامح شخص إلى آخر.
2. **ضعف المطابقة:** كل وجه يأخذ «انطباعًا» من مرجعه فقط، لا هويته الحقيقية.

لذلك ننفذ الصورة على مراحل، وكل مرحلة تُفحص قبل التي بعدها.

## المراحل

### المرحلة 1: لوحة المجلس الفارغ (Plate)
صورة فوتوغرافية للمجلس فارغًا، بزاوية اللقطة S15 نفسها. هذه اللوحة تثبّت الإضاءة والمنظور ومواضع الجلوس لكل ما يأتي بعدها.

```
Architectural interior photograph of a grand traditional Mauritanian majlis hall, empty, shot on ARRI Alexa 35 with a
35mm Cooke S4 lens at T2.8, camera at standing eye height, symmetrical frontal composition. A tall pointed central
arch with real carved plaster and warm light falling through it; two side arches with dark carved wooden mashrabiya
screens; sand-coloured lime-plaster walls with hand-made imperfections; brass lanterns with real flames and a brass
chandelier as the only practical light sources; long low Mauritanian leather and woven cushions against the back wall
in two groups (left pair, right pair) with an open central aisle; deep red hand-knotted Mauritanian carpets with worn
pile and a lighter runner down the aisle. Natural global illumination, soft bounce light on walls, realistic ambient
occlusion in corners, faint haze in the light. Natural colour grading, subtle film grain, no CGI look, no text.
```

### المرحلة 2: إدخال الشخصيات واحدًا واحدًا
نستخدم نموذج **تعديل صور يقبل صورة مرجعية** (Image Editing with Reference). في كل خطوة نعطيه شيئين فقط: **اللوحة الحالية + مرجع شخص واحد**. هكذا لا تختلط الهويات.

الترتيب: إبراهيم انياس (أقصى اليمين)، ثم محمدو النحوي، ثم محمد الحافظ النحوي، ثم الخليل النحوي (أقصى اليسار)، ثم محمد المشري في الممر.

قالب الأمر لكل شيخ:
```
Edit this photograph: seat the man from the reference photo cross-legged on the [RIGHT-MOST / SECOND-FROM-RIGHT /
SECOND-FROM-LEFT / LEFT-MOST] cushion. Keep his face EXACTLY as in the reference — same identity, same bone
structure, same eyes, nose, mouth, beard shape, [glasses description], skin tone and skin marks. Do not beautify,
do not smooth, do not change age. Dress him in [wardrobe]. Light him only with the existing lanterns and the warm
light from the central arch: matching direction, colour temperature and softness; realistic contact shadow where his
body and robe touch the cushion and carpet; natural fabric folds and weight; real skin texture with pores and
wrinkles. Do not change anything else in the photograph.
```

| الشخصية | [glasses description] | [wardrobe] |
|---|---|---|
| إبراهيم انياس | round eyeglasses with a defined upper frame | large voluminous white turban, flowing white daraa with tone-on-tone brocade |
| محمدو النحوي | dark oval prescription glasses; keep all freckles and age spots | white turban, white Mauritanian garments |
| محمد الحافظ النحوي | NO glasses | white turban, bright blue daraa with golden embroidered edge |
| الخليل النحوي | thin dark rectangular eyeglasses | neat white turban, pale-blue patterned silk daraa over a white collared shirt |

قالب الأمر لمحمد المشري (يُرفق معه المرجعان الفرديان):
```
Edit this photograph: place the man from the reference photos standing in the central aisle, slightly forward of
the seated men, body turned three-quarters toward them so his face is visible to the camera, hands relaxed in front.
He must not cover any seated man's face. Keep his face EXACTLY as in the references: deep brown skin, full face,
short neat black beard joined to the moustache, thick black eyebrows. Thin metal-frame glasses, red Mauritanian cap,
white embroidered daraa. Same lighting, shadows and realism rules as the rest of the photograph.
```

### المرحلة 3: فحص الهوية (إلزامي بعد كل إدخال)
- **مقارنة بالعين:** نضع الوجه المولَّد بجانب المرجع. إن تغيّر شكل الأنف أو العينين أو اللحية أو النظارة، تُرفض الخطوة وتُعاد.
- **مقارنة بالأرقام (اختيارية):** نقيس تشابه الوجه بنموذج التعرف على الوجوه InsightFace، وهو يعمل على المعالج العادي بلا كرت شاشة. نحدد حدًّا أدنى للقبول.
- **إذا انحرفت الهوية بعد عدة محاولات:** نصحح الوجه بتقنية **استبدال الوجه بالمرجع الأصلي** (Face Swap، مثل FaceFusion). بها يعود الوجه الحقيقي نفسه، ثم نعيد ضبط إضاءته لتطابق المشهد.

### المرحلة 4: التوحيد النهائي
- تلوين موحد للصورة كلها: درجة حرارة اللون نفسها على الوجوه والجدران.
- حبيبات فيلم (grain) خفيفة موحدة.
- **لا** أدوات «تحسين الوجه» (Face Restore)، لأنها تنعّم البشرة وتغير الملامح.

## معايير القبول (إن لم تتحقق فالعمل غير مكتمل)
- [ ] لا توجد حواف قص، ولا هالات حول الأجسام أو العمائم.
- [ ] لكل شخص ظل تلامس تحته، وظله في اتجاه مصدر الضوء نفسه.
- [ ] إضاءة الوجوه تأتي من الفوانيس والقوس، لا من إضاءة الصور الأصلية.
- [ ] الأحجام متناسبة مع المسافة من الكاميرا.
- [ ] البشرة حقيقية: مسام، وتجاعيد، وتفاوت في اللون، بلا مظهر شمعي.
- [ ] كل وجه مطابق لمرجعه، والوجوه الخمسة مختلفة بوضوح.
- [ ] لا يحجب محمد المشري أي وجه.

## مخاطر معروفة
| الخطر | السبب | الحل |
|---|---|---|
| **الشيخ إبراهيم انياس:** ألوان البشرة وتفاصيلها | مرجعه صورة قديمة بلا ألوان وبدقة منخفضة | نعطي النموذج الصورة الجماعية كمرجع ثانٍ للون فقط، ونراجع النتيجة بعناية |
| **محمد المشري:** مطابقة الوجه من الأمام | صورتاه بنظرة منخفضة | صورة أمامية واضحة له ترفع الدقة كثيرًا |
| **الشيخ محمد الحافظ النحوي:** التفاصيل الدقيقة | دقة مرجعه متوسطة | صورة أوضح إن توفرت |
