.timeout 5000
select c.seq,substr(c.input,9,2) as key,a.asset_id,a.title,a.storage_uri,a.byte_size,a.sha256_hash,
 substr(c.reply,instr(c.reply,'/downloads/file?'),instr(substr(c.reply,instr(c.reply,'/downloads/file?')),')')-1) as link,
 instr(c.reply,'714d11bfcbc001f98cd8a92291a19e3f670c2236ad02771092e0eea826acd13a')>0 and instr(c.reply,'18504')>0 receipt,
 instr(lower(c.reply),'network working group')>0 firstline
 from console_conversations c left join cortex_chat_outputs o on c.seq=o.seq and o.kind='file'
 left join assets a on a.asset_id=o.target
 where c.seq>17 and c.input glob '[[]KQ1223-[ONV][0-9]]*' order by c.seq;
