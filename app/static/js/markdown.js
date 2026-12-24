// Small Markdown renderer for model answers. It only builds DOM nodes with textContent, so nothing in
// an answer (or in a document it quotes) can become live HTML. Links stay plain text on purpose.
// Supports headings, lists (nested by indent), code blocks, tables, quotes, rules, bold, italic, inline code.
const el=(tag,cls,text)=>{const n=document.createElement(tag);if(cls)n.className=cls;if(text!=null)n.textContent=text;return n};

// The lookarounds leave operators (2**10, n*m), prices ($5 and $10) and shell variables ($HOME/bin:$PATH) alone.
const INLINE=/(`[^`\n]+`)|((?<![\w*])\*\*(?=\S)[^\n]+?\*\*(?!\*))|((?<![\w*])\*(?=[^\s*])[^*\n]*[^\s*]\*(?![\w*]))|(\[\d+(?:\s*,\s*\d+)*\])|\$(\S|\S[^$\n]*?\S)\$(?![\w({])/g;
// [1, 4] cites two sources, but [5, 8, 1, 9, 4] is a list from the answer. Citations are written in rising order and
// all point to a source; anything else stays as text.
function citations(group,cite){
  const numbers=group.match(/\d+/g).map(Number),nodes=numbers.map((n,i)=>(!i||n>numbers[i-1])&&cite(n));
  return nodes.every(Boolean)?nodes:[group];
}
function inline(parent,text,cite){
  let at=0;
  for(const m of text.matchAll(INLINE)){
    parent.append(text.slice(at,m.index));at=m.index+m[0].length;
    if(m[1])parent.append(el('code','',m[1].slice(1,-1)));
    else if(m[2])inline(parent.appendChild(el('strong')),m[2].slice(2,-2),cite);
    else if(m[3])inline(parent.appendChild(el('em')),m[3].slice(1,-1),cite);
    else if(m[5])parent.append(m[5]);
    else parent.append(...citations(m[4],cite));
  }
  parent.append(text.slice(at));
}

const FENCE=/^\s*```[^`]*$/,HEADING=/^\s{0,3}(#{1,6})\s+(.*)/,ITEM=/^(\s*)([-*+]|\d+[.)])\s+(.*)/,QUOTE=/^\s*>\s?/,
  RULE=/^\s*([-*_])(\s*\1){2,}\s*$/,TABLE_RULE=/^\s*\|?\s*:?-+:?\s*(\|\s*:?-+:?\s*)*\|?\s*$/;
// A | inside `code` or written as \| belongs to its cell, so it is hidden from split().
const cells=line=>line.trim().replace(/\\\|/g,'\0').replace(/`[^`]+`/g,c=>c.replaceAll('|','\0')).replace(/^\||\|$/g,'').split('|').map(c=>c.trim().replaceAll('\0','|'));

// cite(n) returns a node for citation [n], or null when that source is not available.
function renderMarkdown(text,cite=()=>null){
  const out=document.createDocumentFragment(),lines=text.replace(/\r/g,'').split('\n');
  const isTable=i=>lines[i].includes('|')&&i+1<lines.length&&lines[i+1].includes('-')&&lines[i+1].includes('|')&&TABLE_RULE.test(lines[i+1]);
  const startsBlock=i=>[FENCE,HEADING,ITEM,QUOTE,RULE].some(r=>r.test(lines[i]))||isTable(i);
  let i=0;
  while(i<lines.length){
    const line=lines[i];let m;
    if(!line.trim()){i++;continue}
    if(FENCE.test(line)){
      const code=[],indent=RegExp(`^\\s{0,${line.search(/\S/)}}`);
      i++;while(i<lines.length&&!FENCE.test(lines[i]))code.push(lines[i++].replace(indent,''));i++;
      out.appendChild(el('pre','code')).append(el('code','',code.join('\n')));
    }else if(m=line.match(HEADING)){
      inline(out.appendChild(el(m[1].length<3?'h3':'h4')),m[2],cite);i++;
    }else if(RULE.test(line)){out.append(el('hr'));i++}
    else if(isTable(i)){
      const table=el('table');out.appendChild(el('div','table-wrap')).append(table);
      const row=(cellTag,values)=>{const tr=table.appendChild(el('tr'));values.forEach(v=>inline(tr.appendChild(el(cellTag)),v,cite))};
      row('th',cells(line));i+=2;while(i<lines.length&&lines[i].includes('|'))row('td',cells(lines[i++]));
    }else if(QUOTE.test(line)){
      const quoted=[];while(i<lines.length&&QUOTE.test(lines[i]))quoted.push(lines[i++].replace(QUOTE,''));
      out.appendChild(el('blockquote')).append(renderMarkdown(quoted.join('\n'),cite));
    }else if(ITEM.test(line))i=list(out,lines,i,cite);
    else{
      const para=[line];i++;while(i<lines.length&&lines[i].trim()&&!startsBlock(i))para.push(lines[i++]);
      const p=out.appendChild(el('p'));para.forEach((t,n)=>{if(n)p.append(el('br'));inline(p,t.trim(),cite)});
    }
  }
  return out;
}

// Reads one list starting at line i, nesting by indentation. Returns the index after the list.
function list(parent,lines,i,cite){
  const [,indent,marker]=lines[i].match(ITEM),ordered=/\d/.test(marker),root=parent.appendChild(el(ordered?'ol':'ul'));
  if(ordered)root.start=parseInt(marker);
  let li=null;
  while(i<lines.length){
    if(!lines[i].trim()){ // a blank line ends the list unless the next line continues it
      const next=lines[i+1];if(next===undefined||!(ITEM.test(next)||/^\s{2,}\S/.test(next)))break;i++;continue}
    if(FENCE.test(lines[i]))break; // the code block comes next; a numbered list then resumes with its own number
    const m=lines[i].match(ITEM);
    if(m&&m[1].length>indent.length&&li){i=list(li,lines,i,cite);continue}
    if(m){if(m[1].length<indent.length||/\d/.test(m[2])!==ordered)break;li=root.appendChild(el('li'));inline(li,m[3],cite);i++;continue}
    if(!/^\s+\S/.test(lines[i]))break;
    li.append(el('br'));inline(li,lines[i].trim(),cite);i++;
  }
  return i;
}
