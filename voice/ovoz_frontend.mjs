// Use the tokenizer shipped with the pinned voice model.
import { readFileSync } from 'node:fs';
import { pathToFileURL } from 'node:url';

const { phonemize, splitSentences, MAX_TOKENS } = await import(pathToFileURL(process.argv[2]).href);
const inputs = [];
function append(sentence) {
  const { ids, stress } = phonemize(sentence);
  if (ids.length <= MAX_TOKENS) {
    inputs.push({ ids, stress });
    return;
  }
  const middle = Math.floor(sentence.length / 2);
  let cut = sentence.lastIndexOf(' ', middle);
  if (cut < 1) cut = middle;
  if (cut === 0) throw new Error('Unpronounceable input');
  append(sentence.slice(0, cut).trim());
  append(sentence.slice(cut).trim());
}
for (const sentence of splitSentences(readFileSync(0, 'utf8'))) append(sentence);
process.stdout.write(JSON.stringify(inputs));
