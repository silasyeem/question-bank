# Question bank

Turn your exam PDFs into a searchable collection of questions. Pick a whole question from one paper and part (b) from another, then download an editable Word worksheet and a teacher copy with answers.

**Start here if you have the Codex desktop app and a PDF.** You can leave the files on this GitHub page alone. Codex will install the tool for you.

## 1. Set up once

1. Create a folder called **My Question Bank** on your computer. Put one exam PDF inside. If you have a marking guide, put it in the same folder.
2. Open **My Question Bank** as a project in Codex. Start a chat and paste the message below.

```text
Use $skill-installer to install the transcribe-paper skill from
https://github.com/silasyeem/question-bank/tree/main/transcribe-paper
Tell me when it's installed.
```

3. Once Codex confirms the installation, quit and reopen Codex. Start a new chat in **My Question Bank**.

## 2. Add your first paper

Paste this into the new chat. You can use it as written, even without a marking guide.

```text
$transcribe-paper Turn the exam PDF in this folder into a question bank.
Set up any tools you need. Save the bank in a folder called bank.

Separate the questions, tag them by topic and keep the diagrams and
answer spaces. Let me choose whole questions or parts such as (a) and (b).

Check the answers against the marking guide if there is one.
Otherwise, work out the answers and flag them for me to review.

When you're done, tell me how many questions you found and open
bank/index.html in my browser.
```

Codex may ask permission to download the tools it needs. Once the bank opens, check the question count against the paper. To open it again later, go to **My Question Bank → bank** and double-click **index.html**. Keep the rest of the folder together.

## 3. Make your first worksheet

1. Search for a topic, such as `speed`, or select a chapter. Click **+ Add question** on a question you like.
2. Find another question. Under **Add parts**, click **(b)** to include its shared instructions, diagram and subparts. Click **Clear filters** if you want to browse the other papers.
3. In **Worksheet**, enter a title and use the arrows to put the questions in order.
4. Click **Student copy (.docx)** for the worksheet. Click **Teacher copy (.docx)** for a second file with answers and working. Open each download in Word.

![The worksheet panel contains part (b) of a speed–time graph question and a whole question about average speed from another paper.](docs/worksheet.png)

## Add another paper

Open the same Codex project. Put the new PDF in **My Question Bank**, beside the `bank` folder. If you call it `Paper 2.pdf`, you can paste this message directly. Otherwise, change the filename.

```text
$transcribe-paper Add "Paper 2.pdf" to my existing bank folder.
Keep my earlier questions and corrections. Reuse the same topic tags
where they fit. Open the updated bank when you're done.
```

Refresh the browser if the bank is already open. The **All papers** menu now lists both papers.

## Check or correct a question

Choose **All statuses → With warnings** or **Missing answers** and expand **Teacher notes**. To compare a scan with the transcription, switch between **Original** and **Text + SVG**. Check small details such as minus signs, axis labels and page breaks.

You can ask Codex to fix a single question. Give it the paper name, question number and the change you want.

```text
$transcribe-paper In Paper 2, question 4(b), the graph is missing
its time label. Check the original PDF, restore the label as an
editable text box in Word and update my existing bank.
```

## If you get stuck

- **Codex can't find the skill.** Restart Codex and open a new chat. If it still can't find `$transcribe-paper`, paste the installation message again and ask Codex to check where it installed the skill.
- **You can't find the bank.** Ask Codex to open `bank/index.html` from your project. If you moved the bank, check that the whole `bank` folder moved with it.
- **You'd like to practise first.** After step 1, ask Codex to “Use $transcribe-paper to run the built-in demo in a separate demo folder and open demo/index.html.” Try making the two-question worksheet shown above.

[Manual setup, command-line tools and tests](docs/command-line.md)

Licensed under the [GNU AGPLv3](LICENSE). [JSZip](transcribe-paper/assets/jszip.min.js) includes its MIT licence.
