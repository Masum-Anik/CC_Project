	.file	".cminor_il_c3ruf9gi.ll"
	.text
	.globl	fact                            # -- Begin function fact
	.p2align	4
	.type	fact,@function
fact:                                   # @fact
	.cfi_startproc
# %bb.0:                                # %entry
	pushq	%rax
	.cfi_def_cfa_offset 16
	movl	%edi, 4(%rsp)
	movl	4(%rsp), %eax
	movl	$1, %ecx
	addl	$0, %ecx
	cmpl	%ecx, %eax
	setle	%al
	andb	$1, %al
	movzbl	%al, %eax
	cmpl	$0, %eax
	je	.LBB0_2
# %bb.1:                                # %fall_1
	movl	$1, %eax
	addl	$0, %eax
	popq	%rcx
	.cfi_def_cfa_offset 8
	retq
.LBB0_2:                                # %if_end_2
	.cfi_def_cfa_offset 16
	movl	4(%rsp), %eax
	movl	%eax, (%rsp)                    # 4-byte Spill
	movl	4(%rsp), %edi
	movl	$1, %eax
	addl	$0, %eax
	subl	%eax, %edi
	callq	fact@PLT
	movl	%eax, %ecx
	movl	(%rsp), %eax                    # 4-byte Reload
	imull	%ecx, %eax
	popq	%rcx
	.cfi_def_cfa_offset 8
	retq
.Lfunc_end0:
	.size	fact, .Lfunc_end0-fact
	.cfi_endproc
                                        # -- End function
	.globl	main                            # -- Begin function main
	.p2align	4
	.type	main,@function
main:                                   # @main
	.cfi_startproc
# %bb.0:                                # %entry
	pushq	%rax
	.cfi_def_cfa_offset 16
	movl	$5, %edi
	addl	$0, %edi
	callq	fact@PLT
	movl	$120, %ecx
	addl	$0, %ecx
	cmpl	%ecx, %eax
	setne	%al
	andb	$1, %al
	movzbl	%al, %eax
	cmpl	$0, %eax
	je	.LBB1_2
# %bb.1:                                # %fall_1
	movl	$1, %eax
	addl	$0, %eax
	popq	%rcx
	.cfi_def_cfa_offset 8
	retq
.LBB1_2:                                # %if_end_2
	.cfi_def_cfa_offset 16
	xorl	%eax, %eax
	addl	$0, %eax
	popq	%rcx
	.cfi_def_cfa_offset 8
	retq
.Lfunc_end1:
	.size	main, .Lfunc_end1-main
	.cfi_endproc
                                        # -- End function
	.section	".note.GNU-stack","",@progbits
