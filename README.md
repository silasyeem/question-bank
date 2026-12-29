# Question Bank

Turn your PDF exam papers into a searchable question bank. Choose the questions you want and download an editable Word worksheet, with a separate answer copy for teachers.

[**Try the demo**](https://silasyeem.com/questionbank) with sample questions. You can make a worksheet and download both Word copies without installing anything.

## 1. Set up once

You’ll need the **ChatGPT desktop app** with access to local folders and skills.

Create a folder called **My Question Bank** on your computer. Open it in ChatGPT, start a chat and paste this message.

```text
Install the transcribe-paper skill from
https://github.com/silasyeem/question-bank/tree/main/transcribe-paper
```

When ChatGPT confirms the installation, restart the app and reopen the same folder.

## 2. Add your papers

Put your PDFs in **My Question Bank**. Include the marking guides if you have them. Start a new chat and paste this message.

```text
Use $transcribe-paper to add the PDFs in this folder to my question bank.
Group the questions by topic and flag any answers I should check.
Save the bank in a folder called bank and open it in my browser.
```

To add more papers later, put them in the same folder and ask ChatGPT to add the new files to your existing bank.

## 3. Make a worksheet

1. Search by topic or browse the papers.
2. Click **+ Add question** or select the parts you want.
3. In **Worksheet**, give the worksheet a title and use the arrows to arrange the questions.
4. Download the **Student copy** and **Teacher copy**. You can edit both in Word.

![The question bank shows the available questions on the left and your worksheet on the right.](docs/worksheet.png)

## Open your bank again

Double-click **My Question Bank → bank → index.html**. You can browse and make worksheets offline.

To review an answer, expand **Teacher notes**. If you spot a mistake, tell ChatGPT the paper name, question number and what to change.

[Technical guide](docs/command-line.md) · [GNU AGPLv3](LICENSE) · [JSZip licence](transcribe-paper/assets/jszip.min.js)
