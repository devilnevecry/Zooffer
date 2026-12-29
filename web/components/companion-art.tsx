/** Original vector illustration, not a photograph or a real adoption profile. */
export function CompanionArt() {
  return (
    <svg className="companion-art" viewBox="0 0 480 380" fill="none" aria-hidden="true">
      <defs>
        <pattern id="paper-grain" width="12" height="12" patternUnits="userSpaceOnUse">
          <circle cx="2" cy="2" r="0.5" fill="#244c3c" opacity=".14" />
        </pattern>
      </defs>
      <rect x="0" y="0" width="480" height="380" rx="24" fill="#dce8b9" />
      <rect x="0" y="0" width="480" height="380" rx="24" fill="url(#paper-grain)" />
      <circle cx="263" cy="185" r="134" fill="#edf1d9" />
      <path
        d="M36 327C132 303 327 303 445 327"
        stroke="#244c3c"
        strokeOpacity=".23"
        strokeWidth="2"
        strokeDasharray="3 7"
      />
      <g
        className="companion-dog"
        stroke="#244c3c"
        strokeWidth="4"
        strokeLinejoin="round"
        strokeLinecap="round"
      >
        <path
          d="M84 272Q75 236 89 198Q118 153 174 164Q234 178 245 245L249 314H189L175 280L154 314H91L84 272Z"
          fill="#d89572"
        />
        <path
          d="M101 193Q73 105 137 77Q177 57 214 85L237 110Q270 113 282 135L286 154Q283 171 250 178L211 181Q187 209 149 212"
          fill="#d89572"
        />
        <path d="M150 91Q98 95 92 126Q81 165 118 184Q149 164 152 125" fill="#8a493c" />
        <path d="M253 131Q275 131 283 143L281 155Q269 156 258 145Z" fill="#244c3c" />
        <circle cx="219" cy="117" r="5" fill="#244c3c" stroke="none" />
        <path d="M236 166Q249 171 260 164M176 207L204 215" />
        <path d="M86 245Q43 241 51 203" fill="none" strokeWidth="9" />
        <path d="M113 210Q160 234 214 204" stroke="#f4f2dc" strokeWidth="13" />
        <circle cx="167" cy="226" r="8" fill="#f4f2dc" />
      </g>
      <g
        className="companion-cat"
        stroke="#244c3c"
        strokeWidth="4"
        strokeLinejoin="round"
        strokeLinecap="round"
      >
        <path
          d="M269 236Q298 206 352 217Q399 229 399 276L395 317H275Q246 303 253 277Z"
          fill="#697c54"
        />
        <path d="M389 280Q452 286 431 239Q426 229 425 244" fill="none" strokeWidth="10" />
        <path
          d="M265 220L260 161L302 186Q323 179 344 185L381 157L386 213Q390 248 353 260Q310 273 279 246Q264 235 265 220Z"
          fill="#697c54"
        />
        <path d="M274 177L278 196L293 188M357 189L372 174L374 198" fill="#d89572" strokeWidth="2" />
        <path
          d="M289 219Q296 212 303 219M343 219Q350 212 357 219M317 232L324 236L330 232M324 236V242"
          stroke="#f4f2dc"
          strokeWidth="3"
        />
        <path
          d="M280 234L253 228M279 241L252 242M369 234L394 228M369 241L397 242"
          strokeWidth="2"
        />
        <path d="M301 317L305 278M365 317L361 276" />
      </g>
      <path
        d="M323 82C307 63 280 81 296 101L323 126L350 101C366 81 339 63 323 82Z"
        fill="#d89572"
        stroke="#244c3c"
        strokeWidth="3"
      />
      <path
        d="M376 64L388 51M389 80L410 78M108 59L92 48"
        stroke="#244c3c"
        strokeWidth="3"
        strokeLinecap="round"
      />
      <circle cx="83" cy="93" r="4" fill="#244c3c" />
      <circle cx="412" cy="137" r="4" fill="#244c3c" />
    </svg>
  );
}
