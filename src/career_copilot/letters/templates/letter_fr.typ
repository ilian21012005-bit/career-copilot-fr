#let data = json(bytes(sys.inputs.at("data")))
#let tpl = data.at("template", default: "classique_fr")
#let density = data.at("density", default: "standard")
#let is_compact = density == "compact"

#let font_sans = ("Source Sans 3",)
#let font_serif = ("Source Serif 4",)

#let ink_strong = rgb("#111827")
#let ink = rgb("#27272A")
#let muted = rgb("#64748B")
#let accent = if tpl == "academique_stage" { rgb("#111827") } else { rgb("#0F4C81") }
#let rule_light = rgb("#CBD5E1")

#set document(title: data.subject, author: data.candidate_name)
#set page(
  paper: "a4",
  margin: if is_compact { (x: 19mm, y: 15mm) } else { (x: 25mm, y: 23mm) },
  header: pdf.artifact(place(top + left, rect(width: 100%, height: 2pt, fill: accent))),
  footer: align(left)[
    #text(font: font_sans, size: 8.5pt, fill: muted)[P.J. : Curriculum vitae]
  ],
)
#set text(
  font: font_serif,
  size: if is_compact { 9.7pt } else { 10.8pt },
  fill: ink,
  lang: "fr",
  ligatures: false,
  number-width: "tabular",
  hyphenate: false,
  top-edge: 0.8em,
  bottom-edge: -0.2em,
)
#set par(
  leading: if is_compact { 0.36em } else { 0.44em },
  spacing: if is_compact { 0.72em } else { 1.05em },
  justify: false,
)

// Zone 1 : Expéditeur (haut gauche, écho du CV)
#align(left)[
  #stack(
    spacing: if is_compact { 3pt } else { 4.5pt },
    text(font: font_serif, weight: "bold", size: if is_compact { 13pt } else { 15.5pt }, fill: ink_strong, tracking: -0.01em)[#data.candidate_name],
    ..data.header_lines.map(line_item => text(font: font_sans, size: if is_compact { 8.4pt } else { 8.8pt }, fill: muted)[#line_item]),
  )
]

#v(if is_compact { 5mm } else { 8mm })

// Zone 3 : Destinataire + Lieu & date (droite, AFNOR NF Z 11-001)
#align(right)[
  #stack(
    spacing: if is_compact { 3pt } else { 4pt },
    if data.recipient != "" { text(font: font_sans, weight: "semibold", size: if is_compact { 9.6pt } else { 10.2pt }, fill: ink_strong)[#data.recipient] },
    if data.dateline != "" { text(font: font_sans, size: if is_compact { 8.6pt } else { 9.2pt }, fill: muted)[#data.dateline] },
  )
]

#v(if is_compact { 6mm } else { 11mm })

// Objet sobre souligné d'un filet fin (zéro boîte lourde)
#block(
  width: 100%,
  stroke: (bottom: 0.5pt + rule_light),
  inset: (bottom: if is_compact { 3.5pt } else { 5pt }),
)[
  #text(font: font_sans, weight: "semibold", size: if is_compact { 9.8pt } else { 10.5pt }, fill: accent)[Objet : #data.subject]
]

#v(if is_compact { 6mm } else { 10mm })

#let paras = data.paragraphs
#if paras.len() > 0 [
  #for (idx, para_text) in paras.enumerate() [
    #if idx == paras.len() - 1 [
      #block(breakable: false, width: 100%)[
        #par[#para_text]
        #if data.signature != "" [
          #v(if is_compact { 9mm } else { 15mm })
          #align(right)[
            #text(font: font_serif, weight: "semibold", size: if is_compact { 10.2pt } else { 11pt }, fill: ink_strong)[#data.signature]
          ]
        ]
      ]
    ] else [
      #par[#para_text]
    ]
  ]
] else if data.signature != "" [
  #v(10mm)
  #align(right)[
    #text(font: font_serif, weight: "semibold", fill: ink_strong)[#data.signature]
  ]
]
