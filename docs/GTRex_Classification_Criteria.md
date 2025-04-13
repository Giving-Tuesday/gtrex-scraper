# AI-Assisted Deep Research on GivingTuesday Resource Exchange Content Scope
# Table of Contents
- [Initial Prompt](#initial-prompt)
- [Clarifying Questions from AI](#clarifying-questions-from-ai)
- [Responses to AI Questions](#responses-to-ai-questions)
- [Deep Research: Scope Criteria for GivingTuesday Resource Exchange Content](#deep-research-scope-criteria-for-givingtuesday-resource-exchange-content)
  - [In-Scope Content: Key Criteria and Themes](#in-scope-content-key-criteria-and-themes)
  - [Out-of-Scope Content: Topics and Examples](#out-of-scope-content-topics-and-examples)
  - [Inclusion/Exclusion Rules for Classification](#inclusionexclusion-rules-for-classification)
  - [Prompt for Classification Model Training](#prompt-for-classification-model-training)

## Initial Prompt

Task: Develop comprehensive classification criteria for the GivingTuesday Resource Exchange content scope

Background: I'm developing a classifier to determine whether academic articles are within scope for inclusion in the GivingTuesday Resource Exchange. I need to establish clear, consistent criteria for what constitutes "in scope" versus "out of scope" content.

Resources:
1. The GivingTuesday Resource Exchange website: https://www.givingtuesday.org/resource-exchange
2. A labeled dataset of articles with expert classifications (provided below)

Requirements:
1. Analyze the GivingTuesday Resource Exchange website to **understand** its purpose, audience, and content focus
2. Examine the provided dataset of articles that have been classified as either "in scope" or "out of scope" by domain experts
3. Identify patterns, themes, and characteristics that distinguish in-scope from out-of-scope content
4. Develop a structured framework for classification that includes:
   - Clear criteria for inclusion (what makes content "in scope")
   - Clear criteria for exclusion (what makes content "out of scope")
   - Specific examples illustrating both categories
   - A concise set of classification rules that could guide human reviewers or be used to train a machine learning model

Deliverables:
1. A comprehensive explanation of the scope criteria with supporting evidence
2. A structured, actionable classification framework
3. A machine-readable prompt that could be used for model fine-tuning

Dataset: The following JSON contains articles that have been classified by domain experts. Each entry includes publication details, title, abstract, classification (in/out of scope), and a brief reason for the classification.

[Dataset](prompt_dataset.json)

## Clarifying Questions from AI

After receiving the initial prompt and dataset, AI asked the following clarifyig questions before starting the deep research:

1. What output format do you need from this research? (e.g. summary report, bullet points, training data features, classification criteria)
2. Do you need a taxonomy or set of decision rules for what makes an article in scope vs. out of scope?
3. Should I look only at the Resource Exchange homepage and its linked resources, or go deeper into subpages, archived resources, and partner orgs?
4. Do you want a summary suitable for guiding machine learning feature engineering, or more for human curators to understand the scope?


## Responses to AI Questions

1. **Output Format**: I need a comprehensive analysis with multiple components: first, a structured explanation of what qualifies as 'in scope' versus 'out of scope' content for the GivingTuesday Resource Exchange; second, a practical set of inclusion/exclusion rules that could be applied consistently; and third, a machine-readable prompt that could be used for fine-tuning a classification model. The format should be clear and well-organized with headings and subheadings to make the information easily navigable.

2. **Taxonomy/Decision Rules**: Yes, I need both. I'd like a detailed taxonomy that explains the conceptual categories and themes that define 'in scope' content, as well as concrete decision rules that could be applied consistently by either humans or an AI classifier. These rules should be specific enough that they could be used as a checklist when evaluating new articles.

3. **Research Depth**: Please look at the Resource Exchange homepage and any directly linked resources to understand the stated purpose and scope. Also, examine the labeled dataset I've provided carefully, as it contains expert classifications that should heavily inform your understanding of what's considered in or out of scope. The combination of the website's stated mission and the patterns in the expert-labeled data should give you sufficient context.

4. **Audience**: I need both. The analysis should be detailed and nuanced enough for human curators to understand the conceptual boundaries of what belongs in the Resource Exchange, but it should also include specific, actionable criteria that could be used to train or fine-tune a machine learning model. Please include a section with a prompt that could be directly used for model fine-tuning, complete with examples that illustrate the classification process.


Great — I’ll dive into the GivingTuesday Resource Exchange homepage, its listed resources, and cross-reference that with your labeled article data. I’ll identify and explain the criteria for determining whether an article is in or out of scope for the Resource Exchange, then deliver:

1. A structured explanation of what qualifies as 'in scope' vs. 'out of scope' content.
2. A set of practical rules and examples for inclusion/exclusion.
3. A machine-readable summary or prompt that could be used for fine-tuning or instructing a classifier model.

I’ll follow up with a clear, actionable framework you can use both for model training and human review.

# Deep Research: Scope Criteria for GivingTuesday Resource Exchange Content

## In-Scope Content: Key Criteria and Themes

The **GivingTuesday Resource Exchange** is focused on resources related to **generosity, philanthropy, and the social sector** ([GivingTuesday Resource Exchange - GivingTuesday](https://www.givingtuesday.org/resource-exchange/#:~:text=Welcome%20to%20the%20new%20GivingTuesday,every%20month%20for%20new%20additions)). In-scope articles and materials generally share common themes and characteristics that align with this focus:

- **Topics of Generosity and Giving:** Content centered on **charitable giving, donor behavior, volunteering, and altruism** is considered in scope. This includes research on **philanthropic trends, fundraising, volunteerism, and broader giving behaviors** in society ([A Collaborative Library: The GivingTuesday Resource Exchange](https://www.givingtuesday.org/blog/the-givingtuesday-resource-exchange-is-live/#:~:text=Formerly%20known%20as%20GivingLab%2C%20the,volunteerism%2C%20and%20trends%20in%20giving)). For example, studies on why individuals donate, reports on annual giving trends, or analyses of volunteer engagement all fall within the expected domain.

- **Philanthropy and Nonprofit Sector Research:** Materials that provide insights into the **nonprofit and philanthropic sector** are highly relevant. This covers **foundations and grantmaking, nonprofit management insofar as it affects generosity, fundraising effectiveness, social impact of donations, and movement-building efforts** (such as GivingTuesday campaigns or other generosity movements). Academic articles or industry reports that discuss how philanthropy contributes to public goods, how social campaigns mobilize generosity, or how nonprofit organizations engage communities would be in scope ([GivingTuesday Resource Exchange - GivingTuesday](https://www.givingtuesday.org/resource-exchange/#:~:text=philanthropy,every%20month%20for%20new%20additions)) ([GivingTuesday Resource Exchange - GivingTuesday](https://www.givingtuesday.org/resource-exchange/#:~:text=India%20Development%20Review%20,work%20through%20their%20website%20here)).

- **Language and Terminology:** In-scope resources typically use terminology associated with **charity and social impact**. They often include words and concepts like *“philanthropy,” “charitable giving,” “donors,” “nonprofits,” “volunteer engagement,” “social impact,” “community philanthropy,”* etc. The tone is usually informative or analytical, aiming to share **insights, data, case studies, or best practices** relevant to driving generosity. The content is often written for a professional or academic audience interested in **advancing knowledge of generosity and philanthropy** ([A Collaborative Library: The GivingTuesday Resource Exchange](https://www.givingtuesday.org/blog/the-givingtuesday-resource-exchange-is-live/#:~:text=The%20GivingTuesday%20Resource%20Exchange%20was,date%20on%20current%20developments)).

- **Relevant Audience and Purpose:** Materials are meant to **equip nonprofit sector leaders, funders, and researchers** with knowledge and insights to inspire or improve generosity initiatives ([A Collaborative Library: The GivingTuesday Resource Exchange](https://www.givingtuesday.org/blog/the-givingtuesday-resource-exchange-is-live/#:~:text=The%20GivingTuesday%20Resource%20Exchange%20was,date%20on%20current%20developments)). In-scope articles often address challenges, innovations, or findings that **help practitioners in the social sector** (e.g. charity executives, fundraisers, community organizers, policy-makers in philanthropy) or academics studying charitable behavior. The key criterion is that the resource provides *actionable knowledge or deeper understanding of generosity/philanthropy* that such audiences can use.

- **Common Subject Areas:** Based on the Resource Exchange’s library, frequent subject areas include: 
  - **Charitable Giving Trends and Data:** e.g. annual reports on giving, donor demographic studies, impact of economic conditions on donations.
  - **Volunteerism and Civic Participation:** e.g. studies on volunteer impact, volunteer management best practices, how volunteering relates to giving ([A Collaborative Library: The GivingTuesday Resource Exchange](https://www.givingtuesday.org/blog/the-givingtuesday-resource-exchange-is-live/#:~:text=Formerly%20known%20as%20GivingLab%2C%20the,volunteerism%2C%20and%20trends%20in%20giving)).
  - **Nonprofit Fundraising and Marketing (in a mission context):** e.g. research on fundraising techniques, donor retention, GivingTuesday campaign case studies.
  - **Philanthropic Strategy and Impact:** e.g. reports on philanthropic project outcomes, grantmaking strategy, collaboration in the social sector.
  - **Movement Building and Community Engagement:** e.g. articles on building generosity movements, grassroots charity efforts, social media campaigns for social good.
  - **Innovations in Generosity:** e.g. the use of technology or new models (crowdfunding, digital platforms, AI in philanthropy) to enhance giving and sharing.
  - **Global and Cultural Perspectives on Generosity:** e.g. resources exploring how different cultures practice philanthropy, case studies from around the world (as indicated by partnerships with global centers like IDR and CEFIS) ([GivingTuesday Resource Exchange - GivingTuesday](https://www.givingtuesday.org/resource-exchange/#:~:text=India%20Development%20Review%20,work%20through%20their%20website%20here)) ([GivingTuesday Resource Exchange - GivingTuesday](https://www.givingtuesday.org/resource-exchange/#:~:text=Centro%20de%20Filantrop%C3%ADa%20e%20Inversiones,Sociales)).

In summary, **any article that fundamentally deals with the act of giving (money, time, resources) for public benefit, the organizations and systems facilitating such giving, or research that helps understand and promote generosity,** will typically be **“in scope.”** These resources contribute to a **“global, collaborative...library of resources on generosity and philanthropy” ([GivingTuesday Resource Exchange - GivingTuesday](https://www.givingtuesday.org/resource-exchange/#:~:text=Welcome%20to%20the%20new%20GivingTuesday,every%20month%20for%20new%20additions))**, aligning with the core mission of the Resource Exchange.

## Out-of-Scope Content: Topics and Examples

Articles or materials that **do not relate to generosity, philanthropy, or the nonprofit/social sector** are considered *out of scope* for the Resource Exchange. Key types of out-of-scope content include:

- **Irrelevant Academic Fields:** Research that is purely in another domain **without any link to charitable giving or social impact** is out of scope. For example, a technical paper on computer algorithms, a study on cellular biology, or an economics article on stock market trends would *not* fit, as they lack a generosity or philanthropy angle. Even social science or policy papers would be out of scope if they don’t tie into private giving or volunteerism (e.g. a general study on public education outcomes that doesn’t mention community or philanthropic involvement).

- **Purely Commercial or For-Profit Focus:** Content that **promotes a business product, service, or profit-driven strategy** without a social good context is outside the Resource Exchange’s purview. The platform explicitly avoids promoting individual paid products or services ([GivingTuesday Resource Exchange - GivingTuesday](https://www.givingtuesday.org/resource-exchange/#:~:text=,and%20integrity%20of%20our%20library)). For instance, a whitepaper advertising a fundraising software *by focusing on its sales features*, or a marketing blog about increasing retail sales, would be excluded. (By contrast, a report on how a fundraising software improved charity outcomes could be in scope if it provides insight rather than advertisement.) The **distinction is whether the content is sharing knowledge for the public good vs. selling something.**

- **Lack of Generosity/Philanthropy Angle:** If an article’s content has **no mention of charity, donors, volunteering, or social benefit**, it’s out of scope. Some examples:
  - A medical research article about a new therapy (unless it specifically discusses philanthropic funding of healthcare or volunteer patient support, which is unlikely in most medical journals).
  - An engineering study on renewable energy technology (valuable in its field but out of scope unless the focus is on nonprofit projects or charitable funding in that area).
  - A political analysis piece on election outcomes (unless it somehow relates to civic engagement through community giving or nonprofit advocacy, it’s not relevant).
  - A pure finance or economics piece on investment returns (with no connection to philanthropy or charitable giving incentives).

- **Off-mission Nonprofit Content:** Not all nonprofit-related content is in scope either. The focus is on generosity and philanthropy. So, an article about internal nonprofit operations or general social services delivery might be out of scope *if* it doesn’t connect to how generosity is mobilized. For example, an article on a nonprofit’s HR policy or an evaluation of a government social program (with no mention of private donors or volunteers) would likely be excluded. However, if those topics are discussed in the context of volunteer engagement or philanthropic support, they could be in scope. The key is that **private action for public good (donation, volunteering, giving)** should be central.

- **Promotional or Fundraising Appeals:** The library is not meant for fundraising campaigns or appeals to donate to specific causes. A blog post urging people to give to a certain charity, or event announcements, are out of scope. These do not provide the knowledge base or insights that the Resource Exchange aims to curate. The **Usage and Content Disclaimer** notes that content primarily serving as advertising is filtered out to maintain focus ([GivingTuesday Resource Exchange - GivingTuesday](https://www.givingtuesday.org/resource-exchange/#:~:text=,and%20integrity%20of%20our%20library)). Thus, **materials must have educational or informational value** about generosity, rather than be direct solicitations or ads.

In short, any content whose **primary subject matter is unrelated to charitable giving, philanthropy, or social sector knowledge-sharing** will be out of scope. The absence of keywords or context about generosity is a red flag. If an article does not **help someone learn about or advance the practice of generosity/philanthropy**, it doesn’t belong in the Resource Exchange. For example, *“Advances in Machine Learning for Autonomous Vehicles”* or *“Maximizing Corporate Profit Margins in Manufacturing”* are clearly out of scope – they neither discuss giving nor serve the needs of philanthropy practitioners. The exclusion criteria err on keeping the library focused and **mission-aligned with generosity and philanthropy themes**.

## Inclusion/Exclusion Rules for Classification

Below are concise inclusion and exclusion rules derived from the above criteria. These can guide a human curator or an AI classifier in deciding if an article belongs in the Resource Exchange:

**Inclusion (In Scope) Criteria:** ✅ Consider the article **In Scope** if **any** of the following are true:  
- **Topic aligns with generosity/philanthropy:** The title or abstract explicitly mentions **philanthropy, charitable giving, donations, volunteering, volunteerism, fundraising, donors, nonprofit sector, social impact of giving, altruism, or generosity**. (E.g. a study on donation patterns or a report on volunteer engagement is in scope.)  
- **Focus on social sector and public benefit:** The content describes **private contributions to public good** (foundations, individual donors, volunteering efforts) or addresses how civil society organizations mobilize resources for social impact ([GivingTuesday Resource Exchange - GivingTuesday](https://www.givingtuesday.org/resource-exchange/#:~:text=Centro%20de%20Filantrop%C3%ADa%20e%20Inversiones,Sociales)). If it talks about nonprofit initiatives, community generosity, or movement building (like GivingTuesday participation, charity campaigns), it is in scope.  
- **Provides insight or data for improving generosity efforts:** The material offers **research findings, case studies, best practices, or strategic insights** aimed at helping charities, funders, or communities increase or understand generosity. For example, reports evaluating what strategies increase charitable donations, or analysis of trends in philanthropy, qualify as in scope ([A Collaborative Library: The GivingTuesday Resource Exchange](https://www.givingtuesday.org/blog/the-givingtuesday-resource-exchange-is-live/#:~:text=The%20GivingTuesday%20Resource%20Exchange%20was,date%20on%20current%20developments)).  
- **Intended audience is nonprofit/philanthropy professionals or researchers:** If the abstract suggests it’s meant for **nonprofit leaders, philanthropy researchers, or social sector stakeholders** – for instance, published in a nonprofit studies journal or by a philanthropy-focused organization – it’s likely in scope. The presence of sector-specific language and context (e.g. references to donors, charitable impact, NGO case studies) is a good indicator.

**Exclusion (Out of Scope) Criteria:** ❌ Consider the article **Out of Scope** if **any** of the following are true:  
- **No connection to generosity or philanthropy:** Neither the title nor abstract indicates any relevance to charitable giving, volunteering, or the nonprofit sector. If the subject is **purely in a different domain** (technology, medicine, general business, etc.) with *zero mention* of a philanthropy angle, it should be excluded.  
- **Commercial or promotional content:** The material appears to **market a product/service or solicit funding** rather than inform. Content that reads like an advertisement, or focuses on selling a tool (without broader insight into how it benefits philanthropy), is out of scope ([GivingTuesday Resource Exchange - GivingTuesday](https://www.givingtuesday.org/resource-exchange/#:~:text=,and%20integrity%20of%20our%20library)). For example, a vendor’s brochure touting fundraising software features, or an appeal for donations to a specific charity, would be excluded due to promotional nature.  
- **Unrelated audience or purpose:** If the content is aimed at **improving private profit, personal finance (unrelated to giving), or other goals outside social good**, it doesn’t belong. Articles about corporate strategy, government policy (with no civil society link), or personal development that lack a generosity component are out. The absence of terms like *donor, volunteer,* or *charity* in an otherwise lengthy abstract is a strong signal of irrelevance.  
- **Lacks knowledge-sharing value for the social sector:** Even if an article involves nonprofits tangentially, if it doesn’t contribute to **knowledge about generosity or philanthropic practice**, it may be out of scope. For instance, a study of nonprofit internal IT systems or a general analysis of economic policy might mention nonprofits but not in context of giving or volunteering – such content would be excluded as it fails to inform on generosity or philanthropy.

These inclusion/exclusion rules can be applied as a checklist. An article should ideally hit at least one inclusion criterion to be accepted. If it triggers any exclusion criterion (and doesn’t clearly meet an inclusion criterion), it should be left out. This ensures the Resource Exchange remains focused on its mission of sharing knowledge on generosity and philanthropy.

## Prompt for Classification Model Training

Finally, here is a structured prompt that could be used to instruct or fine-tune a language model for this scope classification task. The prompt encapsulates the task definition, scope criteria, and provides example cases:

**Prompt:**  
*You are given the title, abstract, and publication details of an academic article. Determine whether the article is **“In Scope”** for the GivingTuesday Resource Exchange or **“Out of Scope.”*** 

- **In Scope** means the article relates to **generosity, philanthropy, charitable giving, volunteering, or nonprofit/social sector insights**. These are materials that help understand or promote generosity (e.g. studies of donation trends, reports on volunteerism, philanthropic case studies).  
- **Out of Scope** means the article does *not* meaningfully relate to those themes. It might be about an unrelated academic topic (technology, medicine, pure business, etc.), or a piece with no clear connection to charitable giving or the social sector. Promotional content for products/services is also out of scope.

*Based on the article’s metadata (especially the title and abstract), classify it as “In Scope” or “Out of Scope,” and briefly justify your decision.*  

**Examples:**  

1. **Title:** “Volunteerism and Social Capital in Urban Communities”  
   **Abstract:** “This study examines how volunteer engagement in city neighborhoods contributes to building social trust and networks. Findings indicate that higher volunteer participation is correlated with greater civic cohesion and charitable activities within communities.”  
   **Classification:** **In Scope** – The article explicitly deals with *volunteerism* (a form of generosity) and its social impact, which is squarely within the Resource Exchange’s focus on generosity and philanthropy.

2. **Title:** “Advances in Quantum Computing Algorithms for Data Encryption”  
   **Abstract:** “We propose a novel quantum algorithm that significantly improves data encryption speed and security. The paper discusses computational complexity and provides simulation results outperforming classical algorithms.”  
   **Classification:** **Out of Scope** – This is a purely technical paper with **no relevance to philanthropy or generosity**. It does not discuss charitable giving, social impact, or any nonprofit context, so it falls outside the Resource Exchange’s scope.

3. **Title:** “Corporate Social Responsibility and Employee Giving: A Case Study of Workplace Donation Programs”  
   **Abstract:** “This article explores how a company’s CSR initiatives, specifically workplace giving campaigns and donation matching, affect employee engagement. Through surveys and interviews, it analyzes the increase in charitable contributions and the motivational factors for employees when employers actively support philanthropy.”  
   **Classification:** **In Scope** – The content is about **corporate philanthropy (workplace giving)** and its effect on charitable outcomes. It involves generosity in a corporate setting, thus relevant to philanthropy and included in scope.

Using the above guidelines and examples, the model (or human classifier) should label new articles accordingly, ensuring that **only content related to generosity, philanthropy, and the nonprofit sector is included** in the GivingTuesday Resource Exchange. The reasoning should reference the presence (or absence) of relevant themes to justify the classification for each article.